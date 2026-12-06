from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session

from app.api.deps import require_module_access
from app.core.database import get_db
from app.ml.supplier_risk_predictor import predict_supplier_risks
from app.models import Product, PurchaseOrder, Shipment, Supplier, User
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


class SupplierCreateRequest(BaseModel):
    supplier_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=180)
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    product_categories: list[str] = Field(default_factory=list)
    avg_delivery_time_days: float = Field(gt=0, default=5.0)
    on_time_delivery_rate: float = Field(ge=0, le=100, default=92.0)
    order_fulfillment_rate: float = Field(ge=0, le=100, default=95.0)
    historical_delays: int = Field(ge=0, default=0)
    quality_score: float = Field(ge=0, le=100, default=90.0)


class SupplierUpdateRequest(BaseModel):
    name: Optional[str] = None
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    product_categories: Optional[list[str]] = None
    avg_delivery_time_days: Optional[float] = Field(default=None, gt=0)
    on_time_delivery_rate: Optional[float] = Field(default=None, ge=0, le=100)
    order_fulfillment_rate: Optional[float] = Field(default=None, ge=0, le=100)
    historical_delays: Optional[int] = Field(default=None, ge=0)
    quality_score: Optional[float] = Field(default=None, ge=0, le=100)
    status: Optional[str] = None


@router.get("")
def list_suppliers(
    search: Optional[str] = None,
    country: Optional[str] = None,
    sort_by: str = Query(default="name"),
    sort_dir: str = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require_module_access("suppliers")),
    db: Session = Depends(get_db),
):
    q = db.query(Supplier)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Supplier.name.ilike(term), Supplier.supplier_code.ilike(term), Supplier.country.ilike(term)))
    if country:
        q = q.filter(Supplier.country == country)

    col_map = {
        "name": Supplier.name,
        "on_time_delivery_rate": Supplier.on_time_delivery_rate,
        "quality_score": Supplier.quality_score,
        "avg_delivery_time_days": Supplier.avg_delivery_time_days,
        "historical_delays": Supplier.historical_delays,
    }
    col = col_map.get(sort_by, Supplier.name)
    q = q.order_by(asc(col) if sort_dir == "asc" else desc(col))

    total = q.count()
    rows = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [
            {
                "id": s.id,
                "supplier_code": s.supplier_code,
                "name": s.name,
                "contact_person": s.contact_person,
                "email": s.email,
                "phone": s.phone,
                "city": s.city,
                "country": s.country,
                "product_categories": s.product_categories,
                "avg_delivery_time_days": s.avg_delivery_time_days,
                "on_time_delivery_rate": s.on_time_delivery_rate,
                "order_fulfillment_rate": s.order_fulfillment_rate,
                "historical_delays": s.historical_delays,
                "quality_score": s.quality_score,
                "status": s.status,
                "is_demo": s.is_demo,
            }
            for s in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("", status_code=201)
def create_supplier(
    payload: SupplierCreateRequest,
    user: User = Depends(require_module_access("suppliers", write=True)),
    db: Session = Depends(get_db),
):
    if db.query(Supplier).filter(Supplier.supplier_code == payload.supplier_code.strip()).first():
        raise HTTPException(status_code=409, detail="Supplier code already exists.")
    sup = Supplier(**payload.model_dump(), is_demo=False)
    db.add(sup)
    db.flush()
    record_audit_log(db, "supplier.create", "supplier", str(sup.id), user.id)
    db.commit()
    db.refresh(sup)
    return {"id": sup.id, "supplier_code": sup.supplier_code, "name": sup.name}


@router.get("/{supplier_id}")
def get_supplier_detail(
    supplier_id: int,
    _: User = Depends(require_module_access("suppliers")),
    db: Session = Depends(get_db),
):
    sup = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    products = db.query(Product).filter(Product.supplier_id == sup.id).all()
    pos = db.query(PurchaseOrder).filter(PurchaseOrder.supplier_id == sup.id).order_by(PurchaseOrder.order_date.desc()).limit(15).all()
    shipments = db.query(Shipment).filter(Shipment.supplier_id == sup.id).order_by(Shipment.expected_delivery.desc()).limit(15).all()
    risk_map = {r["supplier_id"]: r for r in predict_supplier_risks(db)["predictions"]}
    risk = risk_map.get(sup.id)

    return {
        "id": sup.id,
        "supplier_code": sup.supplier_code,
        "name": sup.name,
        "contact_person": sup.contact_person,
        "email": sup.email,
        "phone": sup.phone,
        "address": sup.address,
        "city": sup.city,
        "country": sup.country,
        "product_categories": sup.product_categories,
        "avg_delivery_time_days": sup.avg_delivery_time_days,
        "on_time_delivery_rate": sup.on_time_delivery_rate,
        "order_fulfillment_rate": sup.order_fulfillment_rate,
        "historical_delays": sup.historical_delays,
        "quality_score": sup.quality_score,
        "status": sup.status,
        "is_demo": sup.is_demo,
        "predicted_risk": risk,
        "products": [{"id": p.id, "sku": p.sku, "name": p.name, "unit_price": p.unit_price} for p in products],
        "purchase_orders": [
            {"id": po.id, "po_number": po.po_number, "status": po.status, "order_date": po.order_date.isoformat(), "total_amount": po.total_amount}
            for po in pos
        ],
        "shipments": [
            {"id": s.id, "shipment_code": s.shipment_code, "status": s.status, "destination": f"{s.destination_city}, {s.destination_country}"}
            for s in shipments
        ],
    }


@router.put("/{supplier_id}")
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdateRequest,
    user: User = Depends(require_module_access("suppliers", write=True)),
    db: Session = Depends(get_db),
):
    sup = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(sup, k, v)
    record_audit_log(db, "supplier.update", "supplier", str(sup.id), user.id)
    db.commit()
    return {"id": sup.id, "name": sup.name}


@router.delete("/{supplier_id}")
def delete_supplier(
    supplier_id: int,
    user: User = Depends(require_module_access("suppliers", write=True)),
    db: Session = Depends(get_db),
):
    sup = db.query(Supplier).filter(Supplier.id == supplier_id).first()
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found.")
    record_audit_log(db, "supplier.delete", "supplier", str(sup.id), user.id)
    db.delete(sup)
    db.commit()
    return {"message": f"Supplier {sup.name} deleted."}
