from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ml.stockout_predictor import predict_stockout_risks
from app.ml.supplier_risk_predictor import predict_supplier_risks
from app.models.logistics import Shipment
from app.models.supply_chain import Inventory, Product, Supplier


def run_what_if_simulation(
    db: Session,
    scenario_type: str,
    demand_change_pct: float = 0.0,
    supplier_delay_days: int = 0,
    weather_severity: str = "none",
    inventory_change_pct: float = 0.0,
    unavailable_supplier_id: Optional[int] = None,
) -> dict[str, Any]:
    """
    Runs deterministic, model-informed what-if impact estimates against current DB state.
    All results are explicitly marked as simulation estimates.
    """
    stock_report = predict_stockout_risks(db)
    preds = stock_report["predictions"]

    # Map preset scenarios to default parameters if user chose a named preset
    if scenario_type == "demand_surge_20" and demand_change_pct == 0:
        demand_change_pct = 20.0
    elif scenario_type == "supplier_delay_3d" and supplier_delay_days == 0:
        supplier_delay_days = 3
    elif scenario_type == "heavy_rainfall_route" and weather_severity == "none":
        weather_severity = "heavy_rain"
    elif scenario_type == "inventory_drop_30" and inventory_change_pct == 0:
        inventory_change_pct = -30.0
    elif scenario_type == "high_risk_supplier_outage" and unavailable_supplier_id is None:
        sup_risks = predict_supplier_risks(db)["predictions"]
        if sup_risks:
            unavailable_supplier_id = sup_risks[0]["supplier_id"]

    baseline_at_risk = sum(1 for p in preds if p["risk_level"] in {"High", "Critical"})
    baseline_avg_cover = round(
        sum(p["estimated_days_until_stockout"] or 0 for p in preds) / max(1, len(preds)), 1
    )
    total_inv_units = int(db.query(func.coalesce(func.sum(Inventory.current_stock), 0)).scalar() or 0)
    active_shipments = (
        db.query(Shipment)
        .filter(Shipment.status.in_(["Pending", "Processing", "In Transit", "Delayed"]))
        .all()
    )
    baseline_delayed = sum(1 for s in active_shipments if s.status == "Delayed")

    # Apply simulated perturbations
    demand_mult = max(0.2, 1.0 + demand_change_pct / 100.0)
    inv_mult = max(0.0, 1.0 + inventory_change_pct / 100.0)
    weather_delay_hrs = {"none": 0.0, "moderate_rain": 8.0, "heavy_rain": 22.0, "storm": 38.0}.get(
        weather_severity, 12.0
    )

    unavailable_prod_ids: set[int] = set()
    unavailable_supplier_name = None
    if unavailable_supplier_id:
        sup = db.query(Supplier).filter(Supplier.id == unavailable_supplier_id).first()
        if sup:
            unavailable_supplier_name = sup.name
            unavailable_prod_ids = {
                p.id for p in db.query(Product).filter(Product.supplier_id == sup.id).all()
            }

    sim_at_risk = 0
    sim_covers: list[float] = []
    newly_exposed_products: list[dict[str, Any]] = []
    extra_reorder_units = 0

    for p in preds:
        sim_stock = p["current_stock"] * inv_mult
        sim_daily = max(0.2, p["avg_daily_sales"] * demand_mult)
        eff_lead = p["lead_time_days"] + supplier_delay_days + (7 if p["product_id"] in unavailable_prod_ids else 0)
        sim_cover = round(sim_stock / sim_daily, 1)
        sim_covers.append(sim_cover)

        is_exposed = (
            sim_stock <= p["minimum_stock"]
            or sim_cover <= eff_lead
            or p["product_id"] in unavailable_prod_ids
        )
        if is_exposed:
            sim_at_risk += 1
            if p["risk_level"] in {"Low", "Medium"} or p["product_id"] in unavailable_prod_ids:
                gap = max(p["minimum_stock"], int(round(sim_daily * eff_lead * 1.4 - sim_stock)))
                extra_reorder_units += max(0, gap)
                newly_exposed_products.append({
                    "product_id": p["product_id"],
                    "sku": p["sku"],
                    "product_name": p["product_name"],
                    "baseline_risk": p["risk_level"],
                    "simulated_days_cover": sim_cover,
                    "suggested_buffer_units": max(0, gap),
                })

    sim_avg_cover = round(sum(sim_covers) / max(1, len(sim_covers)), 1)
    weather_affected_shipments = (
        max(baseline_delayed, int(round(len(active_shipments) * 0.28)))
        if weather_delay_hrs > 0
        else baseline_delayed
    )
    if supplier_delay_days > 0:
        weather_affected_shipments = min(
            len(active_shipments),
            weather_affected_shipments + max(2, int(round(len(active_shipments) * 0.18))),
        )
    if unavailable_supplier_id:
        sup_shipments = sum(1 for s in active_shipments if s.supplier_id == unavailable_supplier_id)
        weather_affected_shipments = min(len(active_shipments), weather_affected_shipments + sup_shipments)

    suggested_actions = []
    if sim_at_risk > baseline_at_risk:
        suggested_actions.append(
            f"Increase safety stock / trigger early Purchase Orders for {sim_at_risk - baseline_at_risk} newly exposed SKUs (+{extra_reorder_units} units)."
        )
    if weather_delay_hrs > 0 or supplier_delay_days > 0:
        suggested_actions.append(
            f"Add +{round(weather_delay_hrs + supplier_delay_days * 24, 1)}h transit buffer to downstream warehouse replenishment schedules."
        )
    if unavailable_supplier_name:
        suggested_actions.append(
            f"Shift purchase allocations away from {unavailable_supplier_name} to pre-qualified alternate suppliers for {len(unavailable_prod_ids)} SKUs."
        )
    if not suggested_actions:
        suggested_actions.append("Current inventory buffers absorb simulated variance without immediate SLA breach.")

    return {
        "scenario_type": scenario_type,
        "simulated_at": datetime.now(timezone.utc).isoformat(),
        "is_estimate": True,
        "disclaimer": "Scenario outputs are analytical estimates derived from current inventory, sales velocity, and lead-time assumptions—not guaranteed outcomes.",
        "parameters": {
            "demand_change_pct": demand_change_pct,
            "supplier_delay_days": supplier_delay_days,
            "weather_severity": weather_severity,
            "inventory_change_pct": inventory_change_pct,
            "unavailable_supplier_id": unavailable_supplier_id,
            "unavailable_supplier_name": unavailable_supplier_name,
        },
        "baseline": {
            "total_inventory_units": total_inv_units,
            "high_risk_products": baseline_at_risk,
            "avg_days_of_cover": baseline_avg_cover,
            "delayed_shipments": baseline_delayed,
        },
        "simulated": {
            "total_inventory_units": int(round(total_inv_units * inv_mult)),
            "high_risk_products": sim_at_risk,
            "avg_days_of_cover": sim_avg_cover,
            "potentially_delayed_shipments": weather_affected_shipments,
            "estimated_delay_hours_added": round(weather_delay_hrs + supplier_delay_days * 24, 1),
        },
        "impact_summary": {
            "additional_skus_at_risk": max(0, sim_at_risk - baseline_at_risk),
            "cover_change_days": round(sim_avg_cover - baseline_avg_cover, 1),
            "recommended_extra_units": extra_reorder_units,
        },
        "newly_exposed_products": newly_exposed_products[:12],
        "suggested_actions": suggested_actions,
    }
