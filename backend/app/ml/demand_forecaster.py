from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sqlalchemy.orm import Session
from statsmodels.tsa.statespace.sarimax import SARIMAX
from xgboost import XGBRegressor

from app.ml.registry import load_active_model, save_model_artifact
from app.models.supply_chain import Product, Sale

MODEL_NAME_XGB = "demand_forecast_xgboost"
MODEL_NAME_SARIMA = "demand_forecast_sarima"


def _load_sales_dataframe(db: Session) -> pd.DataFrame:
    rows = (
        db.query(
            Sale.product_id,
            Sale.sale_date,
            Sale.quantity,
            Product.category_id,
            Product.unit_price,
        )
        .join(Product, Product.id == Sale.product_id)
        .order_by(Sale.sale_date.asc())
        .all()
    )
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["product_id", "sale_date", "quantity", "category_id", "unit_price"])
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df = df.groupby(["product_id", "category_id", "unit_price", "sale_date"], as_index=False)["quantity"].sum()
    return df.sort_values(["product_id", "sale_date"]).reset_index(drop=True)


def _engineer_demand_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["day_of_week"] = df["sale_date"].dt.dayofweek
    df["day_of_month"] = df["sale_date"].dt.day
    df["month"] = df["sale_date"].dt.month
    df["week_of_year"] = df["sale_date"].dt.isocalendar().week.astype(int)
    df["is_weekend"] = (df["day_of_week"] >= 5).astype(int)

    df["lag_1"] = df.groupby("product_id")["quantity"].shift(1)
    df["lag_7"] = df.groupby("product_id")["quantity"].shift(7)
    df["rolling_mean_7"] = (
        df.groupby("product_id")["quantity"]
        .transform(lambda s: s.shift(1).rolling(7, min_periods=1).mean())
    )
    df["rolling_std_7"] = (
        df.groupby("product_id")["quantity"]
        .transform(lambda s: s.shift(1).rolling(7, min_periods=1).std().fillna(0.0))
    )

    product_medians = df.groupby("product_id")["quantity"].transform("median")
    df["lag_1"] = df["lag_1"].fillna(product_medians).fillna(0.0)
    df["lag_7"] = df["lag_7"].fillna(product_medians).fillna(0.0)
    df["rolling_mean_7"] = df["rolling_mean_7"].fillna(product_medians).fillna(0.0)
    df["rolling_std_7"] = df["rolling_std_7"].fillna(0.0)
    return df


FEATURE_COLS = [
    "product_id",
    "category_id",
    "unit_price",
    "day_of_week",
    "day_of_month",
    "month",
    "week_of_year",
    "is_weekend",
    "lag_1",
    "lag_7",
    "rolling_mean_7",
    "rolling_std_7",
]


def _safe_mape(y_true: np.ndarray, y_pred: np.ndarray) -> float | None:
    mask = y_true > 0
    if not np.any(mask):
        return None
    return round(float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0), 2)


def train_demand_models(db: Session) -> dict[str, Any]:
    raw_df = _load_sales_dataframe(db)
    if len(raw_df) < 30:
        raise ValueError("Insufficient historical sales records (minimum 30 aggregated rows required).")

    feat_df = _engineer_demand_features(raw_df)

    # Chronological 80/20 split by date
    unique_dates = np.sort(feat_df["sale_date"].unique())
    split_idx = max(1, int(len(unique_dates) * 0.8))
    cutoff_date = unique_dates[split_idx - 1]

    train_df = feat_df[feat_df["sale_date"] <= cutoff_date]
    test_df = feat_df[feat_df["sale_date"] > cutoff_date]
    if test_df.empty:
        test_df = feat_df.tail(max(10, len(feat_df) // 5))
        train_df = feat_df.iloc[: len(feat_df) - len(test_df)]

    X_train, y_train = train_df[FEATURE_COLS], train_df["quantity"].values
    X_test, y_test = test_df[FEATURE_COLS], test_df["quantity"].values

    xgb_model = XGBRegressor(
        n_estimators=160,
        max_depth=5,
        learning_rate=0.08,
        subsample=0.85,
        colsample_bytree=0.85,
        random_state=42,
        n_jobs=2,
    )
    xgb_model.fit(X_train, y_train)
    xgb_preds = np.clip(xgb_model.predict(X_test), 0, None)
    residual_std = float(np.std(y_test - xgb_preds)) if len(y_test) > 1 else 2.0

    xgb_metrics = {
        "mae": round(float(mean_absolute_error(y_test, xgb_preds)), 3),
        "rmse": round(float(root_mean_squared_error(y_test, xgb_preds)), 3),
        "mape": _safe_mape(y_test, xgb_preds),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
    }
    xgb_imp = {
        col: round(float(imp), 4)
        for col, imp in zip(FEATURE_COLS, xgb_model.feature_importances_)
    }
    xgb_entry = save_model_artifact(
        db=db,
        model_name=MODEL_NAME_XGB,
        algorithm="XGBoost Regressor",
        artifact_obj={"model": xgb_model, "residual_std": residual_std, "features": FEATURE_COLS},
        metrics=xgb_metrics,
        feature_importance=xgb_imp,
        dataset_version=f"sales-{len(raw_df)}",
    )

    # Train aggregate SARIMA baseline model for seasonal time-series comparison
    daily_total = raw_df.groupby("sale_date")["quantity"].sum().asfreq("D").ffill().fillna(0)
    s_split = max(14, int(len(daily_total) * 0.8))
    s_train, s_test = daily_total.iloc[:s_split], daily_total.iloc[s_split:]
    sarima_fit = SARIMAX(
        s_train,
        order=(1, 1, 1),
        seasonal_order=(1, 0, 1, 7),
        enforce_stationarity=False,
        enforce_invertibility=False,
    ).fit(disp=False)
    sarima_preds = np.clip(sarima_fit.forecast(steps=max(1, len(s_test))).values, 0, None)
    sarima_metrics = {
        "mae": round(float(mean_absolute_error(s_test.values, sarima_preds[: len(s_test)])), 3) if len(s_test) else None,
        "rmse": round(float(root_mean_squared_error(s_test.values, sarima_preds[: len(s_test)])), 3) if len(s_test) else None,
        "mape": _safe_mape(s_test.values, sarima_preds[: len(s_test)]) if len(s_test) else None,
        "train_days": int(len(s_train)),
        "test_days": int(len(s_test)),
    }
    sarima_entry = save_model_artifact(
        db=db,
        model_name=MODEL_NAME_SARIMA,
        algorithm="SARIMA (1,1,1)x(1,0,1,7)",
        artifact_obj={"total_series": daily_total, "residual_std": float(np.std(sarima_fit.resid))},
        metrics=sarima_metrics,
        feature_importance={"seasonal_period_7d": 1.0},
        dataset_version=f"sales-daily-{len(daily_total)}",
    )

    return {
        "xgboost": {
            "version": xgb_entry.version,
            "metrics": xgb_metrics,
            "feature_importance": xgb_imp,
        },
        "sarima": {
            "version": sarima_entry.version,
            "metrics": sarima_metrics,
        },
    }


def forecast_product_demand(
    db: Session,
    product_id: int,
    horizon_days: int = 30,
    granularity: str = "daily",
) -> dict[str, Any]:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise ValueError(f"Product {product_id} not found.")

    sales = (
        db.query(Sale)
        .filter(Sale.product_id == product_id)
        .order_by(Sale.sale_date.asc())
        .all()
    )
    hist_df = pd.DataFrame(
        [{"date": s.sale_date, "quantity": s.quantity} for s in sales]
    )
    if hist_df.empty:
        hist_series = pd.Series([5.0] * 14, index=pd.date_range(end=date.today(), periods=14, freq="D"))
    else:
        hist_df["date"] = pd.to_datetime(hist_df["date"])
        hist_series = hist_df.groupby("date")["quantity"].sum().sort_index()

    historical_points = [
        {"date": idx.date().isoformat(), "actual": int(val)}
        for idx, val in hist_series.tail(30).items()
    ]

    xgb_entry, xgb_bundle = load_active_model(db, MODEL_NAME_XGB)
    sarima_entry, _ = load_active_model(db, MODEL_NAME_SARIMA)

    last_date = hist_series.index.max().date() if len(hist_series) else date.today()
    recent_vals = list(hist_series.tail(14).astype(float).values)
    if not recent_vals:
        recent_vals = [10.0]

    # XGBoost recursive forecast or clearly labeled baseline
    xgb_forecast_rows = []
    if xgb_bundle is not None:
        model = xgb_bundle["model"]
        r_std = float(xgb_bundle.get("residual_std", 2.5))
        buf = list(recent_vals)
        for step in range(1, horizon_days + 1):
            f_date = last_date + timedelta(days=step)
            lag_1 = buf[-1]
            lag_7 = buf[-7] if len(buf) >= 7 else float(np.mean(buf))
            r_mean_7 = float(np.mean(buf[-7:]))
            r_std_7 = float(np.std(buf[-7:]))
            row_x = pd.DataFrame([{
                "product_id": product.id,
                "category_id": product.category_id,
                "unit_price": product.unit_price,
                "day_of_week": f_date.weekday(),
                "day_of_month": f_date.day,
                "month": f_date.month,
                "week_of_year": f_date.isocalendar().week,
                "is_weekend": int(f_date.weekday() >= 5),
                "lag_1": lag_1,
                "lag_7": lag_7,
                "rolling_mean_7": r_mean_7,
                "rolling_std_7": r_std_7,
            }])
            pred_val = max(0.0, float(model.predict(row_x)[0]))
            buf.append(pred_val)
            ci = 1.645 * r_std * np.sqrt(1 + step * 0.04)
            xgb_forecast_rows.append({
                "date": f_date.isoformat(),
                "xgboost_predicted": round(pred_val, 2),
                "lower_bound": round(max(0.0, pred_val - ci), 2),
                "upper_bound": round(pred_val + ci, 2),
            })
        is_ml_trained = True
        prediction_source = f"Trained XGBoost ({xgb_entry.version})"
    else:
        avg_val = float(np.mean(recent_vals))
        std_val = float(np.std(recent_vals)) if len(recent_vals) > 1 else avg_val * 0.15
        for step in range(1, horizon_days + 1):
            f_date = last_date + timedelta(days=step)
            wk_factor = 0.78 if f_date.weekday() >= 5 else 1.08
            pred_val = max(0.0, avg_val * wk_factor)
            xgb_forecast_rows.append({
                "date": f_date.isoformat(),
                "xgboost_predicted": round(pred_val, 2),
                "lower_bound": round(max(0.0, pred_val - std_val), 2),
                "upper_bound": round(pred_val + std_val, 2),
            })
        is_ml_trained = False
        prediction_source = "Moving-Average Baseline (ML model not yet trained)"

    # Product-level SARIMA fit for model comparison when enough history exists
    sarima_values: list[float] = []
    if len(hist_series) >= 14:
        try:
            s_full = hist_series.asfreq("D").ffill().fillna(float(hist_series.mean()))
            s_model = SARIMAX(
                s_full,
                order=(1, 1, 1),
                seasonal_order=(1, 0, 1, 7),
                enforce_stationarity=False,
                enforce_invertibility=False,
            ).fit(disp=False)
            sarima_values = [round(max(0.0, float(v)), 2) for v in s_model.forecast(steps=horizon_days).values]
        except Exception:
            sarima_values = []

    for idx, item in enumerate(xgb_forecast_rows):
        item["sarima_predicted"] = sarima_values[idx] if idx < len(sarima_values) else None

    # Aggregate to weekly or monthly if requested
    forecast_points = xgb_forecast_rows
    if granularity == "weekly":
        df_f = pd.DataFrame(xgb_forecast_rows)
        df_f["period"] = pd.to_datetime(df_f["date"]).dt.to_period("W").astype(str)
        agg_dict = {"xgboost_predicted": "sum", "lower_bound": "sum", "upper_bound": "sum"}
        if df_f["sarima_predicted"].notna().any():
            agg_dict["sarima_predicted"] = "sum"
        grouped = df_f.groupby("period", as_index=False).agg(agg_dict)
        forecast_points = [
            {
                "date": r["period"],
                "xgboost_predicted": round(float(r["xgboost_predicted"]), 1),
                "lower_bound": round(float(r["lower_bound"]), 1),
                "upper_bound": round(float(r["upper_bound"]), 1),
                "sarima_predicted": round(float(r["sarima_predicted"]), 1) if "sarima_predicted" in r and pd.notna(r["sarima_predicted"]) else None,
            }
            for _, r in grouped.iterrows()
        ]
    elif granularity == "monthly":
        df_f = pd.DataFrame(xgb_forecast_rows)
        df_f["period"] = pd.to_datetime(df_f["date"]).dt.to_period("M").astype(str)
        agg_dict = {"xgboost_predicted": "sum", "lower_bound": "sum", "upper_bound": "sum"}
        if df_f["sarima_predicted"].notna().any():
            agg_dict["sarima_predicted"] = "sum"
        grouped = df_f.groupby("period", as_index=False).agg(agg_dict)
        forecast_points = [
            {
                "date": r["period"],
                "xgboost_predicted": round(float(r["xgboost_predicted"]), 1),
                "lower_bound": round(float(r["lower_bound"]), 1),
                "upper_bound": round(float(r["upper_bound"]), 1),
                "sarima_predicted": round(float(r["sarima_predicted"]), 1) if "sarima_predicted" in r and pd.notna(r["sarima_predicted"]) else None,
            }
            for _, r in grouped.iterrows()
        ]

    return {
        "product_id": product.id,
        "sku": product.sku,
        "product_name": product.name,
        "horizon_days": horizon_days,
        "granularity": granularity,
        "is_ml_trained": is_ml_trained,
        "prediction_source": prediction_source,
        "total_predicted_demand": round(sum(x["xgboost_predicted"] for x in xgb_forecast_rows), 1),
        "avg_daily_predicted": round(sum(x["xgboost_predicted"] for x in xgb_forecast_rows) / max(1, horizon_days), 2),
        "xgboost_metrics": xgb_entry.metrics if xgb_entry else None,
        "sarima_metrics": sarima_entry.metrics if sarima_entry else None,
        "historical": historical_points,
        "forecast": forecast_points,
    }
