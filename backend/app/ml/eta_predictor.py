from datetime import timedelta
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error
from sklearn.model_selection import train_test_split
from sqlalchemy.orm import Session
from xgboost import XGBRegressor

from app.ml.registry import load_active_model, save_model_artifact
from app.models.logistics import Shipment

MODEL_NAME = "eta_delay_xgboost"
FEATURES = [
    "distance_km",
    "planned_transit_hours",
    "dispatch_dow",
    "dispatch_hour",
    "weather_precip_mm",
    "weather_wind_kmh",
]


def _extract_shipment_features(shipments: list[Shipment], weather_map: dict[int, dict] | None = None) -> pd.DataFrame:
    rows = []
    for s in shipments:
        dispatch = s.dispatch_date or s.created_at
        planned_hrs = max(
            4.0,
            (s.expected_delivery - dispatch).total_seconds() / 3600.0,
        )
        actual_hrs = (
            (s.actual_delivery - dispatch).total_seconds() / 3600.0
            if s.actual_delivery
            else None
        )
        w = (weather_map or {}).get(s.id, {})
        rows.append({
            "shipment_id": s.id,
            "shipment_code": s.shipment_code,
            "distance_km": float(s.distance_km or 800.0),
            "planned_transit_hours": round(planned_hrs, 2),
            "dispatch_dow": dispatch.weekday(),
            "dispatch_hour": dispatch.hour,
            "weather_precip_mm": float(w.get("precip_mm", 0.0)),
            "weather_wind_kmh": float(w.get("wind_kmh", 12.0)),
            "actual_transit_hours": round(actual_hrs, 2) if actual_hrs is not None else None,
        })
    return pd.DataFrame(rows)


def train_eta_model(db: Session) -> dict[str, Any]:
    delivered = (
        db.query(Shipment)
        .filter(Shipment.status == "Delivered", Shipment.actual_delivery.isnot(None))
        .all()
    )
    if len(delivered) < 15:
        raise ValueError("Need at least 15 delivered shipments with actual delivery timestamps to train ETA model.")

    df = _extract_shipment_features(delivered).dropna(subset=["actual_transit_hours"])
    X = df[FEATURES]
    y = df["actual_transit_hours"].values

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42)
    model = XGBRegressor(
        n_estimators=120,
        max_depth=4,
        learning_rate=0.08,
        random_state=42,
    )
    model.fit(X_train, y_train)
    preds = model.predict(X_test)

    metrics = {
        "mae_hours": round(float(mean_absolute_error(y_test, preds)), 2),
        "rmse_hours": round(float(root_mean_squared_error(y_test, preds)), 2),
        "samples": int(len(df)),
    }
    imp = {col: round(float(v), 4) for col, v in zip(FEATURES, model.feature_importances_)}
    entry = save_model_artifact(
        db=db,
        model_name=MODEL_NAME,
        algorithm="XGBoost Regressor (ETA)",
        artifact_obj={"model": model, "features": FEATURES},
        metrics=metrics,
        feature_importance=imp,
        dataset_version=f"eta-{len(df)}",
    )
    return {"version": entry.version, "metrics": metrics, "feature_importance": imp}


def predict_shipments_eta(db: Session, weather_risk_by_shipment: dict[int, dict] | None = None) -> dict[str, Any]:
    shipments = (
        db.query(Shipment)
        .filter(Shipment.status.in_(["Pending", "Processing", "In Transit", "Delayed", "Delivered"]))
        .order_by(Shipment.expected_delivery.asc())
        .limit(50)
        .all()
    )
    if not shipments:
        return {"is_ml_trained": False, "prediction_source": "No shipments", "predictions": []}

    weather_map: dict[int, dict] = {}
    for sid, info in (weather_risk_by_shipment or {}).items():
        dest_w = info.get("destination_weather") or {}
        weather_map[sid] = {
            "precip_mm": float(dest_w.get("precipitation_mm") or 0.0),
            "wind_kmh": float(dest_w.get("wind_speed_kmh") or 12.0),
            "weather_risk": info.get("weather_risk_level", "Unknown"),
            "weather_score": info.get("weather_risk_score") or 0.0,
        }

    df = _extract_shipment_features(shipments, weather_map)
    entry, bundle = load_active_model(db, MODEL_NAME)
    is_ml_trained = bundle is not None

    if is_ml_trained:
        model = bundle["model"]
        pred_hours = model.predict(df[FEATURES])
        source = f"Trained XGBoost Regressor ({entry.version})"
        metrics = entry.metrics
        importance = entry.feature_importance
    else:
        # Baseline fallback combining planned transit + observed weather penalty
        pred_hours = (
            df["planned_transit_hours"].values
            + df["weather_precip_mm"].values * 0.25
            + np.maximum(0.0, df["weather_wind_kmh"].values - 35.0) * 0.12
        )
        source = "Transit + Weather Heuristic Baseline (ETA model not yet trained)"
        metrics = None
        importance = {"planned_transit_hours": 0.6, "weather_precip_mm": 0.25, "weather_wind_kmh": 0.15}

    results = []
    for idx, shp in enumerate(shipments):
        dispatch = shp.dispatch_date or shp.created_at
        planned_hrs = float(df.iloc[idx]["planned_transit_hours"])
        ml_hrs = max(2.0, float(pred_hours[idx]))
        # Include additive weather adjustment when severe weather exceeds baseline training distribution
        w_info = weather_map.get(shp.id, {})
        w_score = float(w_info.get("weather_score", 0.0))
        if w_score >= 40:
            ml_hrs += round((w_score - 30.0) * 0.15, 2)

        predicted_eta = dispatch + timedelta(hours=ml_hrs)
        expected_delay_hrs = round(ml_hrs - planned_hrs, 1)
        delay_prob = round(min(0.98, max(0.05, 0.18 + max(0.0, expected_delay_hrs) * 0.05 + w_score * 0.004)), 2)

        factors = []
        if expected_delay_hrs > 2.0:
            factors.append(f"Route distance ({shp.distance_km or 0:.0f} km) & transit profile (+{expected_delay_hrs:.1f}h)")
        if w_score >= 18:
            factors.append(f"Weather risk ({w_info.get('weather_risk', 'Moderate')}) along corridor")
        if shp.status == "Delayed":
            factors.append("Shipment currently flagged Delayed in carrier events")
        if not factors:
            factors.append("Normal transit parameters expected")

        results.append({
            "shipment_id": shp.id,
            "shipment_code": shp.shipment_code,
            "origin": f"{shp.origin_city}, {shp.origin_country}",
            "destination": f"{shp.destination_city}, {shp.destination_country}",
            "carrier": shp.carrier,
            "status": shp.status,
            "original_expected_delivery": shp.expected_delivery.isoformat(),
            "ml_predicted_delivery": predicted_eta.isoformat(),
            "actual_delivery": shp.actual_delivery.isoformat() if shp.actual_delivery else None,
            "expected_delay_hours": expected_delay_hrs,
            "delay_probability": delay_prob,
            "weather_risk": w_info.get("weather_risk", "Unknown"),
            "contributing_factors": factors,
            "limitation_note": "Live road-traffic telemetry is not integrated; ETA uses route distance, dispatch timing, historical transit, and Open-Meteo weather.",
        })

    return {
        "is_ml_trained": is_ml_trained,
        "prediction_source": source,
        "metrics": metrics,
        "feature_importance": importance,
        "predictions": results,
    }
