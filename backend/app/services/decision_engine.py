from typing import Any

from sqlalchemy.orm import Session

from app.ml.eta_predictor import predict_shipments_eta
from app.ml.stockout_predictor import predict_stockout_risks
from app.ml.supplier_risk_predictor import predict_supplier_risks
from app.models.intelligence import Alert
from app.models.logistics import Shipment, ShipmentItem
from app.models.supply_chain import Product
from app.services.weather_service import WeatherService


async def evaluate_cross_domain_decisions(db: Session) -> dict[str, Any]:
    """
    Centralized Weather-Aware Decision Support Engine.
    Correlates Open-Meteo shipment weather risk, ETA delay risk, low-stock inventory,
    and high-risk suppliers to generate human-approvable alerts and recommendations.
    """
    weather_svc = WeatherService()
    weather_report = await weather_svc.evaluate_active_shipments_weather(db, limit=25)
    weather_map = {item["shipment_id"]: item for item in weather_report.get("shipments", [])}

    eta_report = predict_shipments_eta(db, weather_risk_by_shipment=weather_map)
    stockout_report = predict_stockout_risks(db)
    supplier_report = predict_supplier_risks(db)

    low_stock_by_product = {
        p["product_id"]: p
        for p in stockout_report.get("predictions", [])
        if p["risk_level"] in {"High", "Critical"}
    }

    recommendations: list[dict[str, Any]] = []
    created_alerts = 0

    for eta in eta_report.get("predictions", []):
        sid = eta["shipment_id"]
        w_info = weather_map.get(sid, {})
        w_level = w_info.get("weather_risk_level", "Low")
        delay_hrs = eta.get("expected_delay_hours", 0.0)

        if w_level in {"High", "Critical"} or delay_hrs >= 4.0:
            # Check whether this shipment carries any low-stock products
            shp_items = db.query(ShipmentItem).filter(ShipmentItem.shipment_id == sid).all()
            impacted_products = []
            for si in shp_items:
                if si.product_id in low_stock_by_product:
                    p_info = low_stock_by_product[si.product_id]
                    impacted_products.append(p_info["product_name"])

            severity = "critical" if (w_level == "Critical" or (w_level == "High" and impacted_products)) else "warning"
            reason = ", ".join(w_info.get("factors", [])[:2]) or ", ".join(eta.get("contributing_factors", [])[:2])
            if impacted_products:
                msg = (
                    f"Shipment {eta['shipment_code']} ({eta['origin']} → {eta['destination']}) faces "
                    f"estimated +{delay_hrs}h delay ({w_level} weather risk: {reason}). "
                    f"Contains low-stock SKU(s): {', '.join(impacted_products[:3])}."
                )
                action = (
                    f"Approve expedited transfer from secondary warehouse or trigger emergency replenishment "
                    f"for {', '.join(impacted_products[:2])}."
                )
            else:
                msg = (
                    f"Shipment {eta['shipment_code']} ({eta['origin']} → {eta['destination']}) has "
                    f"predicted +{delay_hrs}h delay ({w_level} weather risk: {reason})."
                )
                action = "Notify destination warehouse receiving team and review alternate carrier routing."

            title = f"Weather & ETA Risk: {eta['shipment_code']}"
            existing = (
                db.query(Alert)
                .filter(Alert.entity_type == "shipment", Alert.entity_id == sid, Alert.status == "active")
                .first()
            )
            if not existing:
                db.add(
                    Alert(
                        alert_type="weather_shipment_delay",
                        severity=severity,
                        title=title,
                        message=msg,
                        entity_type="shipment",
                        entity_id=sid,
                        recommended_action=action,
                        status="active",
                        requires_approval=True,
                        is_demo=False,
                    )
                )
                created_alerts += 1

            recommendations.append({
                "title": title,
                "severity": severity,
                "entity_type": "shipment",
                "entity_id": sid,
                "message": msg,
                "recommended_action": action,
                "requires_approval": True,
            })

    # Also generate stockout + high-risk supplier alerts
    for sp in stockout_report.get("predictions", [])[:10]:
        if sp["risk_level"] == "Critical":
            prod = db.query(Product).filter(Product.id == sp["product_id"]).first()
            title = f"Critical Stockout Risk: {sp['sku']}"
            msg = (
                f"{sp['product_name']} has {sp['current_stock']} units remaining "
                f"(min threshold {sp['minimum_stock']}, est. {sp['estimated_days_until_stockout']} days cover)."
            )
            action = f"Approve Purchase Order for {sp['suggested_reorder_quantity']} units (suggested date: {sp['suggested_reorder_date'] or 'Immediate'})."
            existing = (
                db.query(Alert)
                .filter(Alert.entity_type == "product", Alert.entity_id == sp["product_id"], Alert.status == "active")
                .first()
            )
            if not existing and prod:
                db.add(
                    Alert(
                        alert_type="stockout_risk",
                        severity="critical",
                        title=title,
                        message=msg,
                        entity_type="product",
                        entity_id=sp["product_id"],
                        recommended_action=action,
                        status="active",
                        requires_approval=True,
                        is_demo=False,
                    )
                )
                created_alerts += 1
            recommendations.append({
                "title": title,
                "severity": "critical",
                "entity_type": "product",
                "entity_id": sp["product_id"],
                "message": msg,
                "recommended_action": action,
                "requires_approval": True,
            })

    for sup in supplier_report.get("predictions", [])[:5]:
        if sup["risk_category"] in {"Critical", "High"}:
            title = f"Supplier SLA Risk: {sup['supplier_name']}"
            msg = (
                f"{sup['supplier_name']} ({sup['supplier_code']}) flagged {sup['risk_category']} risk "
                f"(score {sup['risk_score']}/100, on-time {sup['historical_on_time_rate']}%)."
            )
            action = "Qualify backup supplier for critical SKUs and tighten PO lead-time buffers."
            existing = (
                db.query(Alert)
                .filter(Alert.entity_type == "supplier", Alert.entity_id == sup["supplier_id"], Alert.status == "active")
                .first()
            )
            if not existing:
                db.add(
                    Alert(
                        alert_type="supplier_risk",
                        severity="warning",
                        title=title,
                        message=msg,
                        entity_type="supplier",
                        entity_id=sup["supplier_id"],
                        recommended_action=action,
                        status="active",
                        requires_approval=True,
                        is_demo=False,
                    )
                )
                created_alerts += 1

    db.commit()
    return {
        "new_alerts_created": created_alerts,
        "weather_high_risk_shipments": weather_report.get("high_risk_count", 0),
        "recommendations_count": len(recommendations),
        "recommendations": recommendations[:20],
        "governance_note": "Recommendations require human approval before executing Purchase Orders or shipment rerouting.",
    }
