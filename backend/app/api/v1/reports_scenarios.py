from datetime import date
import io
from typing import Optional

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_module_access
from app.core.database import check_db_health, get_db
from app.models import Alert, User
from app.seed.demo_seed import seed_demo_data
from app.services.audit_service import record_audit_log
from app.services.reports_service import (
    export_report_csv,
    export_report_pdf,
    generate_report_data,
)
from app.services.scenario_service import run_what_if_simulation

router = APIRouter(tags=["Reports, Scenarios & System"])

SCENARIO_PRESETS = [
    {
        "scenario_type": "demand_surge_20",
        "title": "Demand Surge (+20%)",
        "description": "Simulates a 20% increase in daily product demand across all active SKUs.",
        "defaults": {"demand_change_pct": 20.0},
    },
    {
        "scenario_type": "supplier_delay_3d",
        "title": "Supplier Lead-Time Delay (+3 Days)",
        "description": "Simulates a 3-day inbound supplier replenishment delay.",
        "defaults": {"supplier_delay_days": 3},
    },
    {
        "scenario_type": "heavy_rainfall_route",
        "title": "Heavy Rainfall Along Corridor",
        "description": "Simulates severe precipitation impacting active freight transit times.",
        "defaults": {"weather_severity": "heavy_rain"},
    },
    {
        "scenario_type": "inventory_drop_30",
        "title": "Inventory Shock (-30%)",
        "description": "Simulates a sudden 30% reduction in available warehouse stock.",
        "defaults": {"inventory_change_pct": -30.0},
    },
    {
        "scenario_type": "high_risk_supplier_outage",
        "title": "High-Risk Supplier Unavailable",
        "description": "Simulates temporary unavailability of the highest-risk supplier.",
        "defaults": {},
    },
]


@router.get("/reports")
def get_report(
    report_type: str = Query(default="inventory"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    product_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    _: User = Depends(require_module_access("reports")),
    db: Session = Depends(get_db),
):
    return generate_report_data(db, report_type, start_date, end_date, product_id, supplier_id)


@router.get("/reports/export")
def export_report(
    report_type: str = Query(default="inventory"),
    format: str = Query(default="csv"),
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    product_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
    _: User = Depends(require_module_access("reports")),
    db: Session = Depends(get_db),
):
    report = generate_report_data(db, report_type, start_date, end_date, product_id, supplier_id)
    if format.lower() == "pdf":
        pdf_bytes = export_report_pdf(report)
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=supplymind_{report_type}_report.pdf"},
        )
    csv_bytes = export_report_csv(report)
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=supplymind_{report_type}_report.csv"},
    )


class ScenarioSimulateRequest(BaseModel):
    scenario_type: str = Field(default="custom")
    demand_change_pct: float = Field(default=0.0, ge=-80, le=300)
    supplier_delay_days: int = Field(default=0, ge=0, le=60)
    weather_severity: str = Field(default="none")
    inventory_change_pct: float = Field(default=0.0, ge=-90, le=200)
    unavailable_supplier_id: Optional[int] = None


@router.get("/scenarios")
def list_scenario_presets(
    _: User = Depends(require_module_access("scenarios")),
):
    return {"presets": SCENARIO_PRESETS}


@router.post("/scenarios/simulate")
def simulate_scenario(
    payload: ScenarioSimulateRequest,
    user: User = Depends(require_module_access("scenarios")),
    db: Session = Depends(get_db),
):
    res = run_what_if_simulation(
        db=db,
        scenario_type=payload.scenario_type,
        demand_change_pct=payload.demand_change_pct,
        supplier_delay_days=payload.supplier_delay_days,
        weather_severity=payload.weather_severity,
        inventory_change_pct=payload.inventory_change_pct,
        unavailable_supplier_id=payload.unavailable_supplier_id,
    )
    record_audit_log(db, "scenario.simulate", "scenario", payload.scenario_type, user.id)
    db.commit()
    return res


@router.post("/system/reseed-demo")
def reseed_demo_dataset(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    res = seed_demo_data(db, force_reseed=True)
    record_audit_log(db, "system.reseed_demo", "system", user_id=admin_user.id, details=res)
    db.commit()
    return res


@router.get("/system/health")
def system_health():
    db_ok, db_msg = check_db_health()
    return {
        "status": "healthy" if db_ok else "degraded",
        "service": "SupplyMind AI Backend",
        "database": {"connected": db_ok, "detail": db_msg},
    }


@router.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket, db: Session = Depends(get_db)):
    await websocket.accept()
    try:
        active = db.query(Alert).filter(Alert.status == "active").order_by(Alert.created_at.desc()).limit(10).all()
        await websocket.send_json({
            "event": "alerts_snapshot",
            "count": len(active),
            "alerts": [
                {"id": a.id, "title": a.title, "severity": a.severity, "message": a.message}
                for a in active
            ],
        })
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
