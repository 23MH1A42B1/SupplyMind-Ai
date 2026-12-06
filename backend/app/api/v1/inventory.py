from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import asc, desc, or_
from sqlalchemy.orm import Session

from app.api.deps import require_module_access
from app.core.database import get_db
from app.models import (
    Category,
    Inventory,
    InventoryMovement,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    Sale,
    Supplier,
    User,
    Warehouse,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/inventory", tags=["Inventory"])


class ProductCreateRequest(BaseModel):
    sku: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=200)
    description: Optional[str] = None
    category_id: int
    supplier_id: Optional[int] = None
    warehouse_id: int
    unit_price: float = Field(gt=0)
    current_stock: int = Field(ge=0)
    minimum_stock: int = Field(ge=0, default=20)
    reorder_quantity: int = Field(gt=0, default=100)
    maximum_stock: int = Field(gt=0, default=1000)
    lead_time_days: int = Field(ge=1, default=7)


class ProductUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = None
    category_id: Optional[int] = None
    supplier_id: Optional[int] = None
    warehouse_id: Optional[int] = None
    unit_price: Optional[float] = Field(default=None, gt=0)
    current_stock: Optional[int] = Field(default=None, ge=0)
    minimum_stock: Optional[int] = Field(default=None, ge=0)
    reorder_quantity: Optional[int] = Field(default=None, gt=0)
    maximum_stock: Optional[int] = Field(default=None, gt=0)
    lead_time_days: Optional[int] = Field(default=None, ge=1)
    adjustment_note: Optional[str] = None


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: Optional[str] = None


class PurchaseOrderCreateRequest(BaseModel):
    supplier_id: int
    warehouse_id: int
    product_id: int
    quantity: int = Field(gt=0)
    expected_date: Optional[date] = None
    notes: Optional[str] = None


def _compute_stock_status(stock: int, min_stock: int, max_stock: int) -> str:
    if stock <= 0:
        return "Out of Stock"
    if stock <= min_stock:
        return "Low Stock"
    if stock > max_stock:
        return "Overstocked"
    return "In Stock"


@router.get("/meta/options")
def get_inventory_options(
    _: User = Depends(require_module_access("inventory")),
    db: Session = Depends(get_db),
):
    return {
        "categories": [{"id": c.id, "name": c.name, "description": c.description} for c in db.query(Category).order_by(Category.name).all()],
        "warehouses": [
            {"id": w.id, "code": w.code, "name": w.name, "city": w.city, "country": w.country}
            for w in db.query(Warehouse).order_by(Warehouse.code).all()
        ],
        "suppliers": [
            {"id": s.id, "supplier_code": s.supplier_code, "name": s.name}
            for s in db.query(Supplier).order_by(Supplier.name).all()
        ],
    }


@router.post("/categories", status_code=201)
def create_category(
    payload: CategoryCreateRequest,
    user: User = Depends(require_module_access("inventory", write=True)),
    db: Session = Depends(get_db),
):
    if db.query(Category).filter(Category.name == payload.name.strip()).first():
        raise HTTPException(status_code=409, detail="Category already exists.")
    cat = Category(name=payload.name.strip(), description=payload.description, is_demo=False)
    db.add(cat)
    db.flush()
    record_audit_log(db, "category.create", "category", str(cat.id), user.id)
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "name": cat.name, "description": cat.description}


@router.get("/purchase-orders/list")
def list_purchase_orders(
    _: User = Depends(require_module_access("inventory")),
    db: Session = Depends(get_db),
):
    pos = db.query(PurchaseOrder).order_by(PurchaseOrder.order_date.desc()).limit(100).all()
    return [
        {
            "id": po.id,
            "po_number": po.po_number,
            "supplier_name": po.supplier.name if po.supplier else "-",
            "warehouse_code": po.warehouse.code if po.warehouse else "-",
            "status": po.status,
            "order_date": po.order_date.isoformat(),
            "expected_date": po.expected_date.isoformat() if po.expected_date else None,
            "total_amount": po.total_amount,
            "is_demo": po.is_demo,
        }
        for po in pos
    ]


@router.post("/purchase-orders", status_code=201)
def create_purchase_order(
    payload: PurchaseOrderCreateRequest,
    user: User = Depends(require_module_access("inventory", write=True)),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == payload.product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    po_num = f"PO-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    total = round(payload.quantity * prod.unit_price * 0.75, 2)
    po = PurchaseOrder(
        po_number=po_num,
        supplier_id=payload.supplier_id,
        warehouse_id=payload.warehouse_id,
        status="pending",
        order_date=date.today(),
        expected_date=payload.expected_date,
        total_amount=total,
        notes=payload.notes,
        is_demo=False,
    )
    db.add(po)
    db.flush()
    db.add(
        PurchaseOrderItem(
            purchase_order_id=po.id,
            product_id=prod.id,
            quantity=payload.quantity,
            unit_cost=round(prod.unit_price * 0.75, 2),
            is_demo=False,
        )
    )
    record_audit_log(db, "purchase_order.create", "purchase_order", str(po.id), user.id)
    db.commit()
    return {"id": po.id, "po_number": po.po_number, "total_amount": po.total_amount, "status": po.status}


@router.get("")
def list_inventory(
    search: Optional[str] = None,
    category_id: Optional[int] = None,
    warehouse_id: Optional[int] = None,
    stock_status: Optional[str] = None,
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: User = Depends(require_module_access("inventory")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Product, Inventory, Category, Warehouse, Supplier)
        .join(Inventory, Inventory.product_id == Product.id)
        .join(Category, Category.id == Product.category_id)
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .outerjoin(Supplier, Supplier.id == Product.supplier_id)
    )

    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Product.name.ilike(term), Product.sku.ilike(term), Category.name.ilike(term)))
    if category_id:
        q = q.filter(Product.category_id == category_id)
    if warehouse_id:
        q = q.filter(Inventory.warehouse_id == warehouse_id)

    sort_col_map = {
        "name": Product.name,
        "sku": Product.sku,
        "unit_price": Product.unit_price,
        "current_stock": Inventory.current_stock,
        "created_at": Product.created_at,
    }
    col = sort_col_map.get(sort_by, Product.created_at)
    q = q.order_by(asc(col) if sort_dir == "asc" else desc(col))

    all_rows = q.all()
    items = []
    for prod, inv, cat, wh, sup in all_rows:
        st = _compute_stock_status(inv.current_stock, prod.minimum_stock, prod.maximum_stock)
        if stock_status and st != stock_status:
            continue
        items.append({
            "id": prod.id,
            "inventory_id": inv.id,
            "sku": prod.sku,
            "name": prod.name,
            "description": prod.description,
            "category_id": cat.id,
            "category_name": cat.name,
            "warehouse_id": wh.id,
            "warehouse_code": wh.code,
            "warehouse_name": wh.name,
            "supplier_id": sup.id if sup else None,
            "supplier_name": sup.name if sup else None,
            "unit_price": prod.unit_price,
            "current_stock": inv.current_stock,
            "minimum_stock": prod.minimum_stock,
            "reorder_quantity": prod.reorder_quantity,
            "maximum_stock": prod.maximum_stock,
            "inventory_value": round(prod.unit_price * inv.current_stock, 2),
            "stock_status": st,
            "lead_time_days": prod.lead_time_days,
            "is_demo": prod.is_demo,
            "created_at": prod.created_at.isoformat(),
        })

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]
    return {"items": paged, "total": total, "page": page, "page_size": page_size}


@router.post("", status_code=201)
def create_product(
    payload: ProductCreateRequest,
    user: User = Depends(require_module_access("inventory", write=True)),
    db: Session = Depends(get_db),
):
    if db.query(Product).filter(Product.sku == payload.sku.strip()).first():
        raise HTTPException(status_code=409, detail="A product with this SKU already exists.")
    if not db.query(Category).filter(Category.id == payload.category_id).first():
        raise HTTPException(status_code=404, detail="Category not found.")
    if not db.query(Warehouse).filter(Warehouse.id == payload.warehouse_id).first():
        raise HTTPException(status_code=404, detail="Warehouse not found.")

    prod = Product(
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        description=payload.description,
        category_id=payload.category_id,
        supplier_id=payload.supplier_id,
        unit_price=payload.unit_price,
        minimum_stock=payload.minimum_stock,
        reorder_quantity=payload.reorder_quantity,
        maximum_stock=payload.maximum_stock,
        lead_time_days=payload.lead_time_days,
        is_demo=False,
    )
    db.add(prod)
    db.flush()

    inv = Inventory(
        product_id=prod.id,
        warehouse_id=payload.warehouse_id,
        current_stock=payload.current_stock,
        reserved_stock=0,
        last_restocked_at=datetime.now(timezone.utc),
        is_demo=False,
    )
    db.add(inv)
    db.flush()

    db.add(
        InventoryMovement(
            inventory_id=inv.id,
            product_id=prod.id,
            movement_type="inbound",
            quantity_delta=payload.current_stock,
            stock_after=payload.current_stock,
            reference_type="manual_create",
            notes="Initial stock entry",
            is_demo=False,
        )
    )
    record_audit_log(db, "product.create", "product", str(prod.id), user.id, {"sku": prod.sku})
    db.commit()
    return {"id": prod.id, "sku": prod.sku, "name": prod.name}


@router.get("/{product_id}")
def get_product_detail(
    product_id: int,
    _: User = Depends(require_module_access("inventory")),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    inv = db.query(Inventory).filter(Inventory.product_id == prod.id).first()
    movements = (
        db.query(InventoryMovement)
        .filter(InventoryMovement.product_id == prod.id)
        .order_by(InventoryMovement.created_at.desc())
        .limit(30)
        .all()
    )
    sales = (
        db.query(Sale)
        .filter(Sale.product_id == prod.id)
        .order_by(Sale.sale_date.asc())
        .limit(60)
        .all()
    )
    cur_stock = inv.current_stock if inv else 0
    return {
        "id": prod.id,
        "sku": prod.sku,
        "name": prod.name,
        "description": prod.description,
        "category_id": prod.category_id,
        "category_name": prod.category.name if prod.category else None,
        "supplier_id": prod.supplier_id,
        "supplier_name": prod.supplier.name if prod.supplier else None,
        "warehouse_id": inv.warehouse_id if inv else None,
        "warehouse_name": inv.warehouse.name if (inv and inv.warehouse) else None,
        "unit_price": prod.unit_price,
        "current_stock": cur_stock,
        "minimum_stock": prod.minimum_stock,
        "reorder_quantity": prod.reorder_quantity,
        "maximum_stock": prod.maximum_stock,
        "inventory_value": round(prod.unit_price * cur_stock, 2),
        "stock_status": _compute_stock_status(cur_stock, prod.minimum_stock, prod.maximum_stock),
        "lead_time_days": prod.lead_time_days,
        "is_demo": prod.is_demo,
        "created_at": prod.created_at.isoformat(),
        "movements": [
            {
                "id": m.id,
                "movement_type": m.movement_type,
                "quantity_delta": m.quantity_delta,
                "stock_after": m.stock_after,
                "reference_type": m.reference_type,
                "notes": m.notes,
                "created_at": m.created_at.isoformat(),
            }
            for m in movements
        ],
        "sales_history": [
            {"date": s.sale_date.isoformat(), "quantity": s.quantity, "revenue": s.revenue}
            for s in sales
        ],
    }


@router.put("/{product_id}")
def update_product(
    product_id: int,
    payload: ProductUpdateRequest,
    user: User = Depends(require_module_access("inventory", write=True)),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    inv = db.query(Inventory).filter(Inventory.product_id == prod.id).first()

    for field in ["name", "description", "category_id", "supplier_id", "unit_price", "minimum_stock", "reorder_quantity", "maximum_stock", "lead_time_days"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(prod, field, val)

    if inv and payload.warehouse_id is not None:
        inv.warehouse_id = payload.warehouse_id

    if inv and payload.current_stock is not None and payload.current_stock != inv.current_stock:
        delta = payload.current_stock - inv.current_stock
        inv.current_stock = payload.current_stock
        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                product_id=prod.id,
                movement_type="inbound" if delta > 0 else "outbound",
                quantity_delta=delta,
                stock_after=payload.current_stock,
                reference_type="manual_adjustment",
                notes=payload.adjustment_note or "Manual inventory adjustment",
                is_demo=False,
            )
        )

    record_audit_log(db, "product.update", "product", str(prod.id), user.id)
    db.commit()
    return {"id": prod.id, "sku": prod.sku, "name": prod.name}


@router.delete("/{product_id}")
def delete_product(
    product_id: int,
    user: User = Depends(require_module_access("inventory", write=True)),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    record_audit_log(db, "product.delete", "product", str(prod.id), user.id, {"sku": prod.sku})
    db.delete(prod)
    db.commit()
    return {"message": f"Product {prod.sku} deleted."}
