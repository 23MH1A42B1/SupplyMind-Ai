from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import require_module_access
from app.core.database import get_db
from app.ml.eta_predictor import predict_shipments_eta
from app.ml.stockout_predictor import predict_stockout_risks
from app.ml.supplier_risk_predictor import predict_supplier_risks
from app.models import (
    Alert,
    AuditLog,
    Category,
    Inventory,
    Product,
    PurchaseOrder,
    Sale,
    Shipment,
    Supplier,
    User,
    WeatherObservation,
)
from app.services.audit_service import record_audit_log
from app.services.decision_engine import evaluate_cross_domain_decisions

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _resolve_date_window(
    range_key: str,
    start_date: Optional[date],
    end_date: Optional[date],
) -> tuple[date, date]:
    today = date.today()
    if range_key == "today":
        return today, today
    if range_key == "7d":
        return today - timedelta(days=7), today
    if range_key == "90d":
        return today - timedelta(days=90), today
    if range_key == "custom" and start_date and end_date:
        return start_date, end_date
    return today - timedelta(days=30), today


@router.get("/overview")
def get_dashboard_overview(
    range_key: str = Query(default="30d"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    _: User = Depends(require_module_access("dashboard")),
    db: Session = Depends(get_db),
):
    s_date, e_date = _resolve_date_window(range_key, start_date, end_date)

    total_products = db.query(Product).count()
    total_inventory_value = float(
        db.query(func.coalesce(func.sum(Inventory.current_stock * Product.unit_price), 0.0))
        .join(Product, Product.id == Inventory.product_id)
        .scalar() or 0.0
    )
    active_shipments = (
        db.query(Shipment)
        .filter(Shipment.status.in_(["Pending", "Processing", "In Transit", "Delayed"]))
        .count()
    )
    pending_orders = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.status.in_(["pending", "approved", "in_transit"]))
        .count()
    )
    low_stock_products = (
        db.query(Inventory)
        .join(Product, Product.id == Inventory.product_id)
        .filter(Inventory.current_stock <= Product.minimum_stock)
        .count()
    )

    sup_risks = predict_supplier_risks(db)["predictions"]
    high_risk_suppliers = sum(1 for s in sup_risks if s["risk_category"] in {"High", "Critical"})

    eta_preds = predict_shipments_eta(db)["predictions"]
    predicted_delays = sum(1 for e in eta_preds if e["status"] == "Delayed" or e["expected_delay_hours"] >= 2.0)

    weather_alerts = (
        db.query(Alert)
        .filter(Alert.status == "active", Alert.alert_type.in_(["weather_shipment_delay", "weather_warning"]))
        .count()
    )
    if weather_alerts == 0:
        # Count cached severe weather observations if no alert row exists yet
        weather_alerts = (
            db.query(WeatherObservation)
            .filter((WeatherObservation.precipitation_mm >= 10.0) | (WeatherObservation.wind_speed_kmh >= 40.0))
            .count()
        )

    demo_count = db.query(Product).filter(Product.is_demo == True).count()  # noqa: E712

    return {
        "date_range": {"range_key": range_key, "start_date": s_date.isoformat(), "end_date": e_date.isoformat()},
        "contains_demo_data": demo_count > 0,
        "demo_notice": "Includes seeded demonstration supply-chain records alongside any user-created entries." if demo_count > 0 else None,
        "kpis": {
            "total_products": total_products,
            "total_inventory_value": round(total_inventory_value, 2),
            "active_shipments": active_shipments,
            "pending_orders": pending_orders,
            "low_stock_products": low_stock_products,
            "high_risk_suppliers": high_risk_suppliers,
            "predicted_shipment_delays": predicted_delays,
            "weather_risk_alerts": weather_alerts,
        },
    }


@router.get("/analytics")
def get_dashboard_analytics(
    range_key: str = Query(default="30d"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    _: User = Depends(require_module_access("dashboard")),
    db: Session = Depends(get_db),
):
    s_date, e_date = _resolve_date_window(range_key, start_date, end_date)

    # 1. Demand trends
    sales_rows = (
        db.query(Sale.sale_date, func.sum(Sale.quantity), func.sum(Sale.revenue))
        .filter(Sale.sale_date >= s_date, Sale.sale_date <= e_date)
        .group_by(Sale.sale_date)
        .order_by(Sale.sale_date.asc())
        .all()
    )
    demand_trends = [
        {"date": d.isoformat(), "units": int(q or 0), "revenue": round(float(r or 0), 2)}
        for d, q, r in sales_rows
    ]

    # 2. Inventory distribution by category
    inv_dist_rows = (
        db.query(Category.name, func.sum(Inventory.current_stock), func.sum(Inventory.current_stock * Product.unit_price))
        .join(Product, Product.category_id == Category.id)
        .join(Inventory, Inventory.product_id == Product.id)
        .group_by(Category.name)
        .all()
    )
    inventory_distribution = [
        {"category": name, "units": int(u or 0), "value": round(float(v or 0), 2)}
        for name, u, v in inv_dist_rows
    ]

    # 3. Shipment status distribution
    shp_status_rows = (
        db.query(Shipment.status, func.count(Shipment.id))
        .group_by(Shipment.status)
        .all()
    )
    shipment_status_distribution = [
        {"status": st, "count": int(cnt)} for st, cnt in shp_status_rows
    ]

    # 4. Purchase orders summary by status/month
    po_rows = db.query(PurchaseOrder).all()
    po_by_month: dict[str, dict] = {}
    for po in po_rows:
        key = po.order_date.strftime("%Y-%m")
        if key not in po_by_month:
            po_by_month[key] = {"month": key, "orders": 0, "total_amount": 0.0}
        po_by_month[key]["orders"] += 1
        po_by_month[key]["total_amount"] = round(po_by_month[key]["total_amount"] + po.total_amount, 2)
    monthly_purchase_orders = sorted(po_by_month.values(), key=lambda x: x["month"])

    # 5. Top-performing & overall supplier performance
    suppliers = db.query(Supplier).order_by(Supplier.on_time_delivery_rate.desc()).all()
    supplier_performance = [
        {
            "id": s.id,
            "name": s.name[:22],
            "on_time_rate": s.on_time_delivery_rate,
            "fulfillment_rate": s.order_fulfillment_rate,
            "quality_score": s.quality_score,
        }
        for s in suppliers[:8]
    ]

    # 6. Stockout risk distribution
    stock_preds = predict_stockout_risks(db)["predictions"]
    risk_counts = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    for sp in stock_preds:
        risk_counts[sp["risk_level"]] = risk_counts.get(sp["risk_level"], 0) + 1
    stockout_risk_distribution = [{"risk_level": k, "count": v} for k, v in risk_counts.items()]

    # 7. Shipment delay trends (based on expected vs actual / predicted)
    eta_preds = predict_shipments_eta(db)["predictions"]
    delay_trends = [
        {
            "shipment": e["shipment_code"],
            "expected_delay_hours": e["expected_delay_hours"],
            "delay_probability": int(e["delay_probability"] * 100),
        }
        for e in eta_preds[:12]
    ]

    # 8. Weather observations overview (cached real Open-Meteo data)
    obs = db.query(WeatherObservation).order_by(WeatherObservation.observed_at.desc()).limit(10).all()
    weather_overview = [
        {
            "location": o.location_name,
            "temperature_c": o.temperature_c,
            "precipitation_mm": o.precipitation_mm,
            "wind_speed_kmh": o.wind_speed_kmh,
            "condition": o.condition_label,
            "observed_at": o.observed_at.isoformat(),
        }
        for o in obs
    ]

    # Operational tables for executive view
    low_stock_items = [
        {
            "product_id": p["product_id"],
            "sku": p["sku"],
            "name": p["product_name"],
            "current_stock": p["current_stock"],
            "minimum_stock": p["minimum_stock"],
            "risk_level": p["risk_level"],
        }
        for p in stock_preds if p["current_stock"] <= p["minimum_stock"]
    ][:6]

    attention_shipments = [
        {
            "shipment_id": e["shipment_id"],
            "shipment_code": e["shipment_code"],
            "origin": e["origin"],
            "destination": e["destination"],
            "status": e["status"],
            "expected_delay_hours": e["expected_delay_hours"],
        }
        for e in eta_preds if e["status"] == "Delayed" or e["expected_delay_hours"] >= 2.0
    ][:6]

    recent_logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(8).all()
    recent_activities = [
        {
            "id": l.id,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "timestamp": l.created_at.isoformat(),
        }
        for l in recent_logs
    ]

    return {
        "demand_trends": demand_trends,
        "inventory_distribution": inventory_distribution,
        "shipment_status_distribution": shipment_status_distribution,
        "monthly_purchase_orders": monthly_purchase_orders,
        "supplier_performance": supplier_performance,
        "stockout_risk_distribution": stockout_risk_distribution,
        "shipment_delay_trends": delay_trends,
        "weather_overview": weather_overview,
        "top_suppliers": supplier_performance[:5],
        "low_stock_products": low_stock_items,
        "shipments_requiring_attention": attention_shipments,
        "recent_activities": recent_activities,
    }


@router.get("/alerts")
def get_dashboard_alerts(
    status: Optional[str] = Query(default=None),
    _: User = Depends(require_module_access("dashboard")),
    db: Session = Depends(get_db),
):
    q = db.query(Alert)
    if status:
        q = q.filter(Alert.status == status)
    alerts = q.order_by(Alert.created_at.desc()).limit(50).all()
    return [
        {
            "id": a.id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "title": a.title,
            "message": a.message,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "recommended_action": a.recommended_action,
            "status": a.status,
            "requires_approval": a.requires_approval,
            "created_at": a.created_at.isoformat(),
        }
        for a in alerts
    ]


class AlertActionRequest(BaseModel):
    status: str  # acknowledged | resolved


@router.patch("/alerts/{alert_id}")
def update_alert_status(
    alert_id: int,
    payload: AlertActionRequest,
    user: User = Depends(require_module_access("dashboard", write=True)),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if payload.status not in {"active", "acknowledged", "resolved"}:
        raise HTTPException(status_code=400, detail="Invalid alert status.")
    alert.status = payload.status
    record_audit_log(
        db,
        action=f"alert.{payload.status}",
        entity_type="alert",
        entity_id=str(alert.id),
        user_id=user.id,
    )
    db.commit()
    return {"id": alert.id, "status": alert.status}


@router.post("/evaluate-decisions")
async def trigger_decision_engine(
    user: User = Depends(require_module_access("dashboard", write=True)),
    db: Session = Depends(get_db),
):
    result = await evaluate_cross_domain_decisions(db)
    record_audit_log(
        db,
        action="decision_engine.evaluate",
        entity_type="system",
        user_id=user.id,
        details={"new_alerts": result["new_alerts_created"]},
    )
    db.commit()
    return result
