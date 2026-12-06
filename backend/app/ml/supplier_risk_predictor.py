from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sqlalchemy.orm import Session

from app.ml.registry import load_active_model, save_model_artifact
from app.models.supply_chain import Supplier

MODEL_NAME = "supplier_risk_random_forest"
FEATURES = [
    "avg_delivery_time_days",
    "on_time_delivery_rate",
    "order_fulfillment_rate",
    "historical_delays",
    "quality_score",
]


def _load_supplier_df(db: Session) -> pd.DataFrame:
    suppliers = db.query(Supplier).all()
    rows = []
    for s in suppliers:
        # Target risk indicator derived from historical SLA breaches
        high_risk_label = int(
            s.on_time_delivery_rate < 82.0
            or s.historical_delays >= 5
            or s.quality_score < 80.0
        )
        rows.append({
            "supplier_id": s.id,
            "supplier_code": s.supplier_code,
            "name": s.name,
            "country": s.country,
            "avg_delivery_time_days": s.avg_delivery_time_days,
            "on_time_delivery_rate": s.on_time_delivery_rate,
            "order_fulfillment_rate": s.order_fulfillment_rate,
            "historical_delays": s.historical_delays,
            "quality_score": s.quality_score,
            "risk_label": high_risk_label,
        })
    return pd.DataFrame(rows)


def train_supplier_risk_model(db: Session) -> dict[str, Any]:
    df = _load_supplier_df(db)
    if len(df) < 10 or df["risk_label"].nunique() < 2:
        raise ValueError("Insufficient supplier diversity to train Random Forest classifier.")

    X = df[FEATURES]
    y = df["risk_label"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    rf = RandomForestClassifier(n_estimators=150, max_depth=6, random_state=42)
    rf.fit(X_train, y_train)
    preds = rf.predict(X_test)

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, preds)), 3),
        "f1_score": round(float(f1_score(y_test, preds, zero_division=0)), 3),
        "samples": int(len(df)),
    }
    imp = {col: round(float(v), 4) for col, v in zip(FEATURES, rf.feature_importances_)}
    entry = save_model_artifact(
        db=db,
        model_name=MODEL_NAME,
        algorithm="Random Forest Classifier",
        artifact_obj={"model": rf, "features": FEATURES},
        metrics=metrics,
        feature_importance=imp,
        dataset_version=f"suppliers-{len(df)}",
    )
    return {"version": entry.version, "metrics": metrics, "feature_importance": imp}


def predict_supplier_risks(db: Session) -> dict[str, Any]:
    df = _load_supplier_df(db)
    if df.empty:
        return {"is_ml_trained": False, "prediction_source": "No suppliers", "predictions": []}

    entry, bundle = load_active_model(db, MODEL_NAME)
    is_ml_trained = bundle is not None

    if is_ml_trained:
        rf = bundle["model"]
        probs = rf.predict_proba(df[FEATURES])[:, 1]
        source = f"Trained Random Forest Classifier ({entry.version})"
        metrics = entry.metrics
        importance = entry.feature_importance
    else:
        probs = np.clip(
            (100.0 - df["on_time_delivery_rate"].values) * 0.02
            + df["historical_delays"].values * 0.04
            + (100.0 - df["quality_score"].values) * 0.012,
            0.03,
            0.97,
        )
        source = "SLA Weighted Scoring Baseline (Random Forest not yet trained)"
        metrics = None
        importance = {"on_time_delivery_rate": 0.4, "historical_delays": 0.35, "quality_score": 0.25}

    results = []
    for idx, row in df.iterrows():
        score = round(float(probs[idx]) * 100.0, 1)
        if score >= 75:
            cat = "Critical"
        elif score >= 50:
            cat = "High"
        elif score >= 25:
            cat = "Medium"
        else:
            cat = "Low"

        factors = []
        if row["on_time_delivery_rate"] < 85:
            factors.append(f"Below-target on-time delivery ({row['on_time_delivery_rate']}%)")
        if row["historical_delays"] >= 4:
            factors.append(f"Elevated delay history ({int(row['historical_delays'])} incidents)")
        if row["quality_score"] < 85:
            factors.append(f"Quality score under threshold ({row['quality_score']}/100)")
        if row["avg_delivery_time_days"] > 10:
            factors.append(f"Extended average lead time ({row['avg_delivery_time_days']} days)")
        if not factors:
            factors.append("Consistent SLA performance across lead time, fulfillment, and quality")

        results.append({
            "supplier_id": int(row["supplier_id"]),
            "supplier_code": row["supplier_code"],
            "supplier_name": row["name"],
            "country": row["country"],
            "risk_score": score,
            "risk_category": cat,
            "historical_on_time_rate": float(row["on_time_delivery_rate"]),
            "historical_fulfillment_rate": float(row["order_fulfillment_rate"]),
            "historical_quality_score": float(row["quality_score"]),
            "historical_delays": int(row["historical_delays"]),
            "avg_delivery_time_days": float(row["avg_delivery_time_days"]),
            "contributing_factors": factors,
            "explanation": f"Predicted risk {cat} ({score}/100) based on SLA and lead-time indicators.",
        })

    results.sort(key=lambda x: x["risk_score"], reverse=True)
    return {
        "is_ml_trained": is_ml_trained,
        "prediction_source": source,
        "metrics": metrics,
        "feature_importance": importance,
        "predictions": results,
    }
