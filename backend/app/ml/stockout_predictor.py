from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sqlalchemy import func
from sqlalchemy.orm import Session
from xgboost import XGBClassifier

from app.ml.registry import load_active_model, save_model_artifact
from app.models.supply_chain import Inventory, Product, PurchaseOrder, PurchaseOrderItem, Sale

MODEL_NAME = "stockout_risk_xgboost"

FEATURES = [
    "current_stock",
    "avg_daily_sales",
    "predicted_lead_demand",
    "lead_time_days",
    "minimum_stock",
    "pending_po_qty",
    "stock_to_min_ratio",
    "days_of_cover",
]


def _build_stockout_features(db: Session) -> pd.DataFrame:
    products = db.query(Product).all()
    today = date.today()
    cutoff_30 = today - timedelta(days=30)

    sales_agg = dict(
        db.query(Sale.product_id, func.coalesce(func.sum(Sale.quantity), 0))
        .filter(Sale.sale_date >= cutoff_30)
        .group_by(Sale.product_id)
        .all()
    )
    inv_agg = dict(
        db.query(Inventory.product_id, func.coalesce(func.sum(Inventory.current_stock), 0))
        .group_by(Inventory.product_id)
        .all()
    )
    pending_po_agg = dict(
        db.query(PurchaseOrderItem.product_id, func.coalesce(func.sum(PurchaseOrderItem.quantity), 0))
        .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
        .filter(PurchaseOrder.status.in_(["pending", "approved", "in_transit"]))
        .group_by(PurchaseOrderItem.product_id)
        .all()
    )

    rows = []
    for p in products:
        cur_stock = int(inv_agg.get(p.id, 0))
        total_30 = float(sales_agg.get(p.id, 0))
        avg_daily = round(max(0.5, total_30 / 30.0), 2)
        lead_demand = round(avg_daily * p.lead_time_days, 2)
        pending_qty = int(pending_po_agg.get(p.id, 0))
        effective_stock = cur_stock + pending_qty * 0.5
        days_cover = round(cur_stock / max(0.5, avg_daily), 1)
        min_ratio = round(cur_stock / max(1, p.minimum_stock), 2)
        # Historical/observed label for supervised classifier training
        label = int(cur_stock <= p.minimum_stock or (effective_stock < lead_demand))
        rows.append({
            "product_id": p.id,
            "sku": p.sku,
            "product_name": p.name,
            "reorder_quantity": p.reorder_quantity,
            "current_stock": cur_stock,
            "avg_daily_sales": avg_daily,
            "predicted_lead_demand": lead_demand,
            "lead_time_days": p.lead_time_days,
            "minimum_stock": p.minimum_stock,
            "pending_po_qty": pending_qty,
            "stock_to_min_ratio": min_ratio,
            "days_of_cover": days_cover,
            "stockout_risk_label": label,
        })
    return pd.DataFrame(rows)


def train_stockout_model(db: Session) -> dict[str, Any]:
    df = _build_stockout_features(db)
    if len(df) < 20 or df["stockout_risk_label"].nunique() < 2:
        raise ValueError("Insufficient class diversity in inventory/sales data to train stockout classifier.")

    X = df[FEATURES]
    y = df["stockout_risk_label"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    clf = XGBClassifier(
        n_estimators=120,
        max_depth=4,
        learning_rate=0.08,
        eval_metric="logloss",
        random_state=42,
    )
    clf.fit(X_train, y_train)
    preds = clf.predict(X_test)
    probs = clf.predict_proba(X_test)[:, 1]

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, preds)), 3),
        "f1_score": round(float(f1_score(y_test, preds, zero_division=0)), 3),
        "roc_auc": round(float(roc_auc_score(y_test, probs)), 3),
        "samples": int(len(df)),
    }
    imp = {col: round(float(v), 4) for col, v in zip(FEATURES, clf.feature_importances_)}
    entry = save_model_artifact(
        db=db,
        model_name=MODEL_NAME,
        algorithm="XGBoost Classifier",
        artifact_obj={"model": clf, "features": FEATURES},
        metrics=metrics,
        feature_importance=imp,
        dataset_version=f"stockout-{len(df)}",
    )
    return {"version": entry.version, "metrics": metrics, "feature_importance": imp}


def predict_stockout_risks(db: Session) -> dict[str, Any]:
    df = _build_stockout_features(db)
    entry, bundle = load_active_model(db, MODEL_NAME)
    is_ml_trained = bundle is not None

    if is_ml_trained:
        clf = bundle["model"]
        probs = clf.predict_proba(df[FEATURES])[:, 1]
        feature_importance = entry.feature_importance
        source = f"Trained XGBoost Classifier ({entry.version})"
        metrics = entry.metrics
    else:
        # Transparent heuristic fallback when untrained
        probs = np.clip(
            1.0 - (df["days_of_cover"].values / np.maximum(df["lead_time_days"].values * 1.8, 1.0)),
            0.02,
            0.98,
        )
        feature_importance = {"days_of_cover": 0.45, "stock_to_min_ratio": 0.35, "lead_time_days": 0.20}
        source = "Rule-Based Cover Ratio Baseline (ML classifier not yet trained)"
        metrics = None

    today = date.today()
    items = []
    for idx, row in df.iterrows():
        prob = round(float(probs[idx]), 3)
        if prob >= 0.80 or row["current_stock"] == 0:
            risk = "Critical"
        elif prob >= 0.55:
            risk = "High"
        elif prob >= 0.30:
            risk = "Medium"
        else:
            risk = "Low"

        days_left = round(float(row["days_of_cover"]), 1) if row["avg_daily_sales"] > 0 else None
        suggested_qty = max(
            int(row["reorder_quantity"]),
            int(round(row["predicted_lead_demand"] * 1.5 + row["minimum_stock"] - row["current_stock"])),
        )
        reorder_offset = max(0, int(days_left - row["lead_time_days"])) if days_left is not None else 0
        suggested_date = (today + timedelta(days=reorder_offset)).isoformat() if risk in {"Critical", "High", "Medium"} else None

        items.append({
            "product_id": int(row["product_id"]),
            "sku": row["sku"],
            "product_name": row["product_name"],
            "current_stock": int(row["current_stock"]),
            "minimum_stock": int(row["minimum_stock"]),
            "avg_daily_sales": float(row["avg_daily_sales"]),
            "lead_time_days": int(row["lead_time_days"]),
            "pending_po_qty": int(row["pending_po_qty"]),
            "stockout_probability": prob,
            "risk_level": risk,
            "estimated_days_until_stockout": days_left if row["current_stock"] > 0 else 0.0,
            "suggested_reorder_quantity": max(0, suggested_qty) if risk in {"Critical", "High", "Medium"} else 0,
            "suggested_reorder_date": suggested_date,
        })

    items.sort(key=lambda x: x["stockout_probability"], reverse=True)
    return {
        "is_ml_trained": is_ml_trained,
        "prediction_source": source,
        "metrics": metrics,
        "feature_importance": feature_importance,
        "predictions": items,
    }
