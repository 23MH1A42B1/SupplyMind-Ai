import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import require_module_access
from app.core.database import get_db
from app.ml.anomaly_detector import run_anomaly_detection
from app.ml.demand_forecaster import (
    MODEL_NAME_SARIMA,
    MODEL_NAME_XGB,
    forecast_product_demand,
    train_demand_models,
)
from app.ml.eta_predictor import predict_shipments_eta, train_eta_model
from app.ml.registry import list_model_statuses
from app.ml.stockout_predictor import predict_stockout_risks, train_stockout_model
from app.ml.supplier_risk_predictor import predict_supplier_risks, train_supplier_risk_model
from app.models import Anomaly, ModelRegistry, Product, User
from app.services.audit_service import record_audit_log
from app.services.weather_service import WeatherService

router = APIRouter(tags=["Machine Learning & Intelligence"])


# --- Demand Forecasting ---

@router.get("/demand/forecast")
def get_demand_forecast(
    product_id: Optional[int] = None,
    horizon_days: int = Query(default=30, ge=7, le=90),
    granularity: str = Query(default="daily"),
    export: Optional[str] = None,
    _: User = Depends(require_module_access("demand")),
    db: Session = Depends(get_db),
):
    if product_id is None:
        first_prod = db.query(Product).order_by(Product.id.asc()).first()
        if not first_prod:
            raise HTTPException(status_code=404, detail="No products available for forecasting.")
        product_id = first_prod.id

    try:
        result = forecast_product_demand(db, product_id, horizon_days=horizon_days, granularity=granularity)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    if export == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Date", "XGBoost Predicted", "Lower Bound", "Upper Bound", "SARIMA Predicted"])
        for row in result["forecast"]:
            writer.writerow([
                row["date"],
                row["xgboost_predicted"],
                row["lower_bound"],
                row["upper_bound"],
                row.get("sarima_predicted") if row.get("sarima_predicted") is not None else "",
            ])
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=demand_forecast_{result['sku']}.csv"},
        )
    return result


@router.post("/demand/train")
def train_demand(
    user: User = Depends(require_module_access("demand", write=True)),
    db: Session = Depends(get_db),
):
    try:
        result = train_demand_models(db)
        record_audit_log(db, "ml.train_demand", "model", MODEL_NAME_XGB, user.id, result)
        db.commit()
        return {"status": "trained", **result}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/demand/evaluation")
def get_demand_evaluation(
    _: User = Depends(require_module_access("demand")),
    db: Session = Depends(get_db),
):
    xgb = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.model_name == MODEL_NAME_XGB, ModelRegistry.is_active == True)  # noqa: E712
        .first()
    )
    sarima = (
        db.query(ModelRegistry)
        .filter(ModelRegistry.model_name == MODEL_NAME_SARIMA, ModelRegistry.is_active == True)  # noqa: E712
        .first()
    )
    return {
        "xgboost": {
            "trained": bool(xgb),
            "version": xgb.version if xgb else None,
            "metrics": xgb.metrics if xgb else None,
            "feature_importance": xgb.feature_importance if xgb else None,
            "trained_at": xgb.trained_at.isoformat() if (xgb and xgb.trained_at) else None,
        },
        "sarima": {
            "trained": bool(sarima),
            "version": sarima.version if sarima else None,
            "metrics": sarima.metrics if sarima else None,
            "trained_at": sarima.trained_at.isoformat() if (sarima and sarima.trained_at) else None,
        },
    }


# --- Stockout Prediction ---

@router.get("/stockout/predictions")
def get_stockout_predictions(
    risk_level: Optional[str] = None,
    _: User = Depends(require_module_access("stockout")),
    db: Session = Depends(get_db),
):
    report = predict_stockout_risks(db)
    if risk_level:
        report["predictions"] = [p for p in report["predictions"] if p["risk_level"] == risk_level]
    return report


@router.post("/stockout/predict")
def train_and_predict_stockout(
    user: User = Depends(require_module_access("stockout", write=True)),
    db: Session = Depends(get_db),
):
    try:
        train_res = train_stockout_model(db)
        record_audit_log(db, "ml.train_stockout", "model", "stockout_risk_xgboost", user.id, train_res)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"training": train_res, **predict_stockout_risks(db)}


# --- ETA Prediction ---

@router.get("/eta/predictions")
async def get_eta_predictions(
    _: User = Depends(require_module_access("shipments")),
    db: Session = Depends(get_db),
):
    w_svc = WeatherService()
    w_rep = await w_svc.evaluate_active_shipments_weather(db, limit=25)
    w_map = {s["shipment_id"]: s for s in w_rep.get("shipments", [])}
    return predict_shipments_eta(db, weather_risk_by_shipment=w_map)


@router.post("/eta/predict")
async def train_and_predict_eta(
    user: User = Depends(require_module_access("shipments", write=True)),
    db: Session = Depends(get_db),
):
    try:
        train_res = train_eta_model(db)
        record_audit_log(db, "ml.train_eta", "model", "eta_delay_xgboost", user.id, train_res)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    w_svc = WeatherService()
    w_rep = await w_svc.evaluate_active_shipments_weather(db, limit=25)
    w_map = {s["shipment_id"]: s for s in w_rep.get("shipments", [])}
    return {"training": train_res, **predict_shipments_eta(db, weather_risk_by_shipment=w_map)}


# --- Supplier Risk ---

@router.get("/supplier-risk/predictions")
def get_supplier_risks(
    _: User = Depends(require_module_access("supplier_risk")),
    db: Session = Depends(get_db),
):
    return predict_supplier_risks(db)


@router.post("/supplier-risk/predict")
def train_and_predict_supplier_risks(
    user: User = Depends(require_module_access("supplier_risk", write=True)),
    db: Session = Depends(get_db),
):
    try:
        train_res = train_supplier_risk_model(db)
        record_audit_log(db, "ml.train_supplier_risk", "model", "supplier_risk_random_forest", user.id, train_res)
        db.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"training": train_res, **predict_supplier_risks(db)}


# --- Anomaly Detection ---

@router.get("/anomalies")
def list_anomalies(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    _: User = Depends(require_module_access("anomalies")),
    db: Session = Depends(get_db),
):
    q = db.query(Anomaly)
    if status:
        q = q.filter(Anomaly.status == status)
    if severity:
        q = q.filter(Anomaly.severity == severity)
    rows = q.order_by(Anomaly.detected_at.desc()).limit(100).all()
    return [
        {
            "id": a.id,
            "anomaly_code": a.anomaly_code,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "entity_label": a.entity_label,
            "anomaly_type": a.anomaly_type,
            "detected_value": a.detected_value,
            "expected_range": a.expected_range,
            "anomaly_score": a.anomaly_score,
            "severity": a.severity,
            "detected_at": a.detected_at.isoformat(),
            "explanation": a.explanation,
            "status": a.status,
            "resolution_comments": a.resolution_comments,
        }
        for a in rows
    ]


@router.post("/anomalies/detect")
def trigger_anomaly_detection(
    user: User = Depends(require_module_access("anomalies", write=True)),
    db: Session = Depends(get_db),
):
    res = run_anomaly_detection(db)
    record_audit_log(db, "ml.detect_anomalies", "model", "isolation_forest", user.id, res)
    db.commit()
    return res


class AnomalyStatusUpdate(BaseModel):
    status: str  # open | investigated | resolved
    comments: Optional[str] = None


@router.patch("/anomalies/{anomaly_id}/status")
def update_anomaly_status(
    anomaly_id: int,
    payload: AnomalyStatusUpdate,
    user: User = Depends(require_module_access("anomalies", write=True)),
    db: Session = Depends(get_db),
):
    anom = db.query(Anomaly).filter(Anomaly.id == anomaly_id).first()
    if not anom:
        raise HTTPException(status_code=404, detail="Anomaly not found.")
    if payload.status not in {"open", "investigated", "resolved"}:
        raise HTTPException(status_code=400, detail="Invalid anomaly status.")
    anom.status = payload.status
    if payload.comments is not None:
        anom.resolution_comments = payload.comments
    record_audit_log(db, "anomaly.status_update", "anomaly", str(anom.id), user.id, {"status": payload.status})
    db.commit()
    return {"id": anom.id, "status": anom.status, "resolution_comments": anom.resolution_comments}


@router.get("/models/status")
def get_models_status(
    _: User = Depends(require_module_access("dashboard")),
    db: Session = Depends(get_db),
):
    return {"models": list_model_statuses(db)}
