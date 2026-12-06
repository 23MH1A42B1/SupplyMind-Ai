from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.api.deps import require_module_access
from app.core.database import get_db
from app.models import Product, Shipment, ShipmentEvent, ShipmentItem, Supplier, User, Warehouse
from app.seed.demo_seed import _haversine_km, _interpolate_waypoints
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/shipments", tags=["Shipments"])

VALID_STATUSES = {"Pending", "Processing", "In Transit", "Delayed", "Delivered", "Cancelled"}


class ShipmentCreateRequest(BaseModel):
    shipment_code: str = Field(min_length=3, max_length=64)
    supplier_id: Optional[int] = None
    warehouse_id: Optional[int] = None
    origin_city: str
    origin_country: str
    origin_lat: float
    origin_lon: float
    destination_city: str
    destination_country: str
    destination_lat: float
    destination_lon: float
    carrier: str
    status: str = "Pending"
    expected_delivery: datetime
    product_id: Optional[int] = None
    quantity: int = Field(default=50, ge=1)
    notes: Optional[str] = None


class ShipmentUpdateRequest(BaseModel):
    status: Optional[str] = None
    carrier: Optional[str] = None
    expected_delivery: Optional[datetime] = None
    actual_delivery: Optional[datetime] = None
    notes: Optional[str] = None


class ShipmentEventCreateRequest(BaseModel):
    location: str
    status: str
    description: str


@router.get("")
def list_shipments(
    search: Optional[str] = None,
    status: Optional[str] = None,
    carrier: Optional[str] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require_module_access("shipments")),
    db: Session = Depends(get_db),
):
    q = db.query(Shipment)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Shipment.shipment_code.ilike(term),
                Shipment.origin_city.ilike(term),
                Shipment.destination_city.ilike(term),
                Shipment.carrier.ilike(term),
            )
        )
    if status:
        q = q.filter(Shipment.status == status)
    if carrier:
        q = q.filter(Shipment.carrier == carrier)

    total = q.count()
    rows = q.order_by(desc(Shipment.expected_delivery)).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "id": s.id,
                "shipment_code": s.shipment_code,
                "origin_city": s.origin_city,
                "origin_country": s.origin_country,
                "destination_city": s.destination_city,
                "destination_country": s.destination_country,
                "distance_km": s.distance_km,
                "carrier": s.carrier,
                "status": s.status,
                "supplier_name": s.supplier.name if s.supplier else None,
                "dispatch_date": s.dispatch_date.isoformat() if s.dispatch_date else None,
                "expected_delivery": s.expected_delivery.isoformat(),
                "actual_delivery": s.actual_delivery.isoformat() if s.actual_delivery else None,
                "is_demo": s.is_demo,
            }
            for s in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", status_code=201)
def create_shipment(
    payload: ShipmentCreateRequest,
    user: User = Depends(require_module_access("shipments", write=True)),
    db: Session = Depends(get_db),
):
    if db.query(Shipment).filter(Shipment.shipment_code == payload.shipment_code.strip()).first():
        raise HTTPException(status_code=409, detail="Shipment code already exists.")
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid shipment status. Valid: {', '.join(VALID_STATUSES)}")

    dist = _haversine_km(payload.origin_lat, payload.origin_lon, payload.destination_lat, payload.destination_lon)
    waypoints = _interpolate_waypoints(payload.origin_lat, payload.origin_lon, payload.destination_lat, payload.destination_lon)
    now = datetime.now(timezone.utc)

    shp = Shipment(
        shipment_code=payload.shipment_code.strip(),
        supplier_id=payload.supplier_id,
        warehouse_id=payload.warehouse_id,
        origin_city=payload.origin_city,
        origin_country=payload.origin_country,
        origin_lat=payload.origin_lat,
        origin_lon=payload.origin_lon,
        destination_city=payload.destination_city,
        destination_country=payload.destination_country,
        destination_lat=payload.destination_lat,
        destination_lon=payload.destination_lon,
        route_waypoints=waypoints,
        distance_km=dist,
        carrier=payload.carrier,
        status=payload.status,
        dispatch_date=now,
        expected_delivery=payload.expected_delivery,
        notes=payload.notes,
        is_demo=False,
    )
    db.add(shp)
    db.flush()

    if payload.product_id:
        db.add(ShipmentItem(shipment_id=shp.id, product_id=payload.product_id, quantity=payload.quantity, is_demo=False))
    db.add(
        ShipmentEvent(
            shipment_id=shp.id,
            event_time=now,
            location=f"{payload.origin_city}, {payload.origin_country}",
            status=payload.status,
            description=f"Shipment created and assigned to {payload.carrier}.",
            is_demo=False,
        )
    )
    record_audit_log(db, "shipment.create", "shipment", str(shp.id), user.id)
    db.commit()
    return {"id": shp.id, "shipment_code": shp.shipment_code, "distance_km": dist}


@router.get("/{shipment_id}")
def get_shipment_detail(
    shipment_id: int,
    _: User = Depends(require_module_access("shipments")),
    db: Session = Depends(get_db),
):
    s = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Shipment not found.")
    return {
        "id": s.id,
        "shipment_code": s.shipment_code,
        "supplier_id": s.supplier_id,
        "supplier_name": s.supplier.name if s.supplier else None,
        "warehouse_id": s.warehouse_id,
        "warehouse_name": s.warehouse.name if s.warehouse else None,
        "origin_city": s.origin_city,
        "origin_country": s.origin_country,
        "origin_lat": s.origin_lat,
        "origin_lon": s.origin_lon,
        "destination_city": s.destination_city,
        "destination_country": s.destination_country,
        "destination_lat": s.destination_lat,
        "destination_lon": s.destination_lon,
        "route_waypoints": s.route_waypoints,
        "distance_km": s.distance_km,
        "carrier": s.carrier,
        "status": s.status,
        "dispatch_date": s.dispatch_date.isoformat() if s.dispatch_date else None,
        "expected_delivery": s.expected_delivery.isoformat(),
        "actual_delivery": s.actual_delivery.isoformat() if s.actual_delivery else None,
        "notes": s.notes,
        "is_demo": s.is_demo,
        "tracking_disclaimer": "Route map displays stored origin, destination, and planned corridor waypoints (no simulated live vehicle GPS).",
        "items": [
            {
                "product_id": it.product_id,
                "sku": it.product.sku if it.product else None,
                "product_name": it.product.name if it.product else None,
                "quantity": it.quantity,
            }
            for it in s.items
        ],
        "events": [
            {
                "id": ev.id,
                "event_time": ev.event_time.isoformat(),
                "location": ev.location,
                "status": ev.status,
                "description": ev.description,
            }
            for ev in s.events
        ],
    }


@router.put("/{shipment_id}")
def update_shipment(
    shipment_id: int,
    payload: ShipmentUpdateRequest,
    user: User = Depends(require_module_access("shipments", write=True)),
    db: Session = Depends(get_db),
):
    s = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Shipment not found.")
    if payload.status and payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid shipment status.")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    if payload.status == "Delivered" and not s.actual_delivery:
        s.actual_delivery = datetime.now(timezone.utc)
    if payload.status:
        db.add(
            ShipmentEvent(
                shipment_id=s.id,
                event_time=datetime.now(timezone.utc),
                location=f"{s.destination_city}, {s.destination_country}",
                status=payload.status,
                description=f"Status updated to {payload.status}.",
                is_demo=False,
            )
        )
    record_audit_log(db, "shipment.update", "shipment", str(s.id), user.id)
    db.commit()
    return {"id": s.id, "shipment_code": s.shipment_code, "status": s.status}


@router.get("/{shipment_id}/events")
def get_shipment_events(
    shipment_id: int,
    _: User = Depends(require_module_access("shipments")),
    db: Session = Depends(get_db),
):
    s = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Shipment not found.")
    return [
        {
            "id": ev.id,
            "event_time": ev.event_time.isoformat(),
            "location": ev.location,
            "status": ev.status,
            "description": ev.description,
        }
        for ev in s.events
    ]


@router.post("/{shipment_id}/events", status_code=201)
def add_shipment_event(
    shipment_id: int,
    payload: ShipmentEventCreateRequest,
    user: User = Depends(require_module_access("shipments", write=True)),
    db: Session = Depends(get_db),
):
    s = db.query(Shipment).filter(Shipment.id == shipment_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Shipment not found.")
    ev = ShipmentEvent(
        shipment_id=s.id,
        event_time=datetime.now(timezone.utc),
        location=payload.location,
        status=payload.status,
        description=payload.description,
        is_demo=False,
    )
    db.add(ev)
    record_audit_log(db, "shipment.event_add", "shipment", str(s.id), user.id)
    db.commit()
    return {"id": ev.id, "status": ev.status}
