from datetime import date, datetime, timedelta, timezone
import math
import random
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    Alert,
    Anomaly,
    Category,
    Inventory,
    InventoryMovement,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    Sale,
    Shipment,
    ShipmentEvent,
    ShipmentItem,
    Supplier,
    User,
    Warehouse,
)
from app.services.auth_service import ensure_roles_seeded


WAREHOUSE_DATA = [
    ("WH-RTM", "Rotterdam Europort Hub", "Rotterdam", "Netherlands", 51.9244, 4.4777, 85000),
    ("WH-SIN", "Singapore Jurong Logistics Center", "Singapore", "Singapore", 1.3521, 103.8198, 95000),
    ("WH-ORD", "Chicago Midwest Distribution", "Chicago", "United States", 41.8781, -87.6298, 75000),
    ("WH-BOM", "Mumbai Nhava Sheva Terminal", "Mumbai", "India", 19.0760, 72.8777, 70000),
    ("WH-HAM", "Hamburg Elbe Fulfillment Hub", "Hamburg", "Germany", 53.5511, 9.9937, 65000),
    ("WH-LAX", "Los Angeles Pacific Gateway", "Los Angeles", "United States", 33.7405, -118.2719, 80000),
]

CATEGORY_DATA = [
    ("Semiconductors & Controllers", "Microcontrollers, power ICs, industrial PLCs, and sensor boards"),
    ("Industrial Bearings & Motors", "Precision ball bearings, servo motors, and gearboxes"),
    ("Packaging & Crates", "Heavy-duty corrugated pallets, ESD packaging, and reusable crates"),
    ("Cold-Chain Containers", "Insulated shipping containers and phase-change cooling packs"),
    ("Cables & Switchgear", "Shielded industrial harnesses, breakers, and power distribution"),
    ("Hydraulics & Valves", "High-pressure valves, actuators, and hydraulic manifolds"),
    ("Safety & PPE", "Industrial protective gear, respirators, and compliance kits"),
    ("Polymers & Resins", "Injection-molding pellets, industrial adhesives, and coatings"),
]

CITY_COORDS = [
    ("Shenzhen", "China", 22.5431, 114.0579),
    ("Tokyo", "Japan", 35.6762, 139.6503),
    ("Seoul", "South Korea", 37.5665, 126.9780),
    ("Taipei", "Taiwan", 25.0330, 121.5654),
    ("Munich", "Germany", 48.1351, 11.5820),
    ("Milan", "Italy", 45.4642, 9.1900),
    ("Lyon", "France", 45.7640, 4.8357),
    ("Pune", "India", 18.5204, 73.8567),
    ("Chennai", "India", 13.0827, 80.2707),
    ("Houston", "United States", 29.7604, -95.3698),
    ("Detroit", "United States", 42.3314, -83.0458),
    ("Toronto", "Canada", 43.6532, -79.3832),
    ("Monterrey", "Mexico", 25.6866, -100.3161),
    ("Manchester", "United Kingdom", 53.4808, -2.2426),
    ("Antwerp", "Belgium", 51.2194, 4.4025),
    ("Osaka", "Japan", 34.6937, 135.5023),
    ("Bangkok", "Thailand", 13.7563, 100.5018),
    ("Ho Chi Minh City", "Vietnam", 10.8231, 106.6297),
    ("Gdansk", "Poland", 54.3520, 18.6466),
    ("Bilbao", "Spain", 43.2630, -2.9350),
    ("Kaohsiung", "Taiwan", 22.6273, 120.3014),
    ("Zurich", "Switzerland", 47.3769, 8.5417),
    ("Busan", "South Korea", 35.1796, 129.0756),
    ("Seattle", "United States", 47.6062, -122.3321),
]

SUPPLIER_PREFIXES = [
    "Apex", "Nordic", "Pacific", "Vanguard", "Meridian", "Helios", "Titan", "Kestrel",
    "Atlas", "Vertex", "Horizon", "Stratos", "Aegis", "Solstice", "Cobalt", "Summit",
    "Quantum", "Prime", "Orion", "Delta", "Nexus", "Vector", "Cascade", "Zenith",
]

SUPPLIER_SUFFIXES = [
    "Components Ltd", "Industrial Corp", "Precision GmbH", "Manufacturing Co",
    "Logistics Supply", "Systems Inc", "Materials Group", "Tech Industries",
]

PRODUCT_NOUNS = [
    "PLC Module", "Servo Drive", "Ball Bearing SKF", "ESD Crate", "Thermal Container",
    "Control Harness", "Solenoid Valve", "Circuit Breaker", "Polymer Resin Bag",
    "Hydraulic Actuator", "Power Converter", "Optical Encoder", "Linear Rail",
    "Pressure Manifold", "Safety Respirator Kit", "Insulated Liner", "Shielded Busbar",
    "Stepper Motor", "Filter Cartridge", "Stainless Flange", "Coupling Assembly",
    "Relay Matrix",
]

CARRIERS = [
    "Maersk Air & Sea", "DHL Global Forwarding", "Kuehne+Nagel", "FedEx Freight",
    "UPS Supply Chain", "DB Schenker", "DSV Global",
]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 1)


def _interpolate_waypoints(lat1: float, lon1: float, lat2: float, lon2: float, steps: int = 3) -> list[dict]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        pts.append({
            "lat": round(lat1 + (lat2 - lat1) * t, 4),
            "lon": round(lon1 + (lon2 - lon1) * t, 4),
            "label": "Origin" if i == 0 else ("Destination" if i == steps else f"Waypoint {i}"),
        })
    return pts


def seed_demo_users(db: Session) -> None:
    roles = ensure_roles_seeded(db)
    demo_accounts = [
        ("admin@supplymind.ai", "Elena Vance", "Admin", "Executive Operations", "Admin1234!"),
        ("manager@supplymind.ai", "Marcus Chen", "Supply Chain Manager", "Global Supply Chain", "Manager1234!"),
        ("inventory@supplymind.ai", "Priya Nair", "Inventory Manager", "Inventory Planning", "Inventory1234!"),
        ("logistics@supplymind.ai", "Lucas Weber", "Logistics Manager", "Freight & Logistics", "Logistics1234!"),
        ("viewer@supplymind.ai", "Sofia Rossi", "Viewer", "Analytics Read-Only", "Viewer1234!"),
    ]
    for email, name, role_name, dept, pwd in demo_accounts:
        existing = db.query(User).filter(User.email == email).first()
        if not existing:
            db.add(
                User(
                    email=email,
                    full_name=name,
                    password_hash=hash_password(pwd),
                    role_id=roles[role_name].id,
                    department=dept,
                    is_active=True,
                )
            )
    db.commit()


def seed_demo_data(db: Session, force_reseed: bool = False) -> dict:
    seed_demo_users(db)

    if not force_reseed and db.query(Product).count() >= 100:
        return {
            "seeded": False,
            "message": "Database already contains supply-chain data.",
            "products": db.query(Product).count(),
            "suppliers": db.query(Supplier).count(),
            "shipments": db.query(Shipment).count(),
        }

    if force_reseed:
        # Clear demo-flagged operational records in dependency-safe order
        for model in [
            Alert,
            Anomaly,
            ShipmentEvent,
            ShipmentItem,
            Shipment,
            PurchaseOrderItem,
            PurchaseOrder,
            Sale,
            InventoryMovement,
            Inventory,
            Product,
            Supplier,
            Warehouse,
            Category,
        ]:
            db.query(model).filter(model.is_demo == True).delete(synchronize_session=False)  # noqa: E712
        db.commit()

    rng = random.Random(42)
    now = datetime.now(timezone.utc)
    today = date.today()

    # 1. Categories
    categories: list[Category] = []
    for name, desc in CATEGORY_DATA:
        cat = db.query(Category).filter(Category.name == name).first()
        if not cat:
            cat = Category(name=name, description=desc, is_demo=True)
            db.add(cat)
            db.flush()
        categories.append(cat)

    # 2. Warehouses (6)
    warehouses: list[Warehouse] = []
    for code, name, city, country, lat, lon, cap in WAREHOUSE_DATA:
        wh = db.query(Warehouse).filter(Warehouse.code == code).first()
        if not wh:
            wh = Warehouse(
                code=code,
                name=name,
                city=city,
                country=country,
                latitude=lat,
                longitude=lon,
                capacity_units=cap,
                is_demo=True,
            )
            db.add(wh)
            db.flush()
        warehouses.append(wh)

    # 3. Suppliers (24)
    suppliers: list[Supplier] = []
    for i in range(24):
        code = f"SUP-{1001 + i}"
        existing = db.query(Supplier).filter(Supplier.supplier_code == code).first()
        if existing:
            suppliers.append(existing)
            continue
        city, country, lat, lon = CITY_COORDS[i % len(CITY_COORDS)]
        is_risky = i in {3, 7, 12, 18, 21}
        on_time = round(rng.uniform(58.0, 76.0) if is_risky else rng.uniform(86.0, 99.2), 1)
        fulfillment = round(rng.uniform(70.0, 84.0) if is_risky else rng.uniform(91.0, 99.5), 1)
        quality = round(rng.uniform(68.0, 82.0) if is_risky else rng.uniform(87.0, 98.8), 1)
        delays = rng.randint(6, 15) if is_risky else rng.randint(0, 3)
        avg_days = round(rng.uniform(9.5, 16.0) if is_risky else rng.uniform(3.0, 8.5), 1)
        sup = Supplier(
            supplier_code=code,
            name=f"{SUPPLIER_PREFIXES[i]} {SUPPLIER_SUFFIXES[i % len(SUPPLIER_SUFFIXES)]}",
            contact_person=f"Contact {SUPPLIER_PREFIXES[i]}",
            email=f"ops@{SUPPLIER_PREFIXES[i].lower()}supply.example.com",
            phone=f"+1-555-01{10 + i:02d}",
            address=f"{100 + i * 7} Industrial Parkway, {city}",
            city=city,
            country=country,
            latitude=lat,
            longitude=lon,
            product_categories=[
                categories[i % len(categories)].name,
                categories[(i + 2) % len(categories)].name,
            ],
            avg_delivery_time_days=avg_days,
            on_time_delivery_rate=on_time,
            order_fulfillment_rate=fulfillment,
            historical_delays=delays,
            quality_score=quality,
            status="active",
            is_demo=True,
        )
        db.add(sup)
        db.flush()
        suppliers.append(sup)

    # 4. Products (110) + Inventory + Movements
    products: list[Product] = []
    inventories: list[Inventory] = []
    for idx in range(110):
        sku = f"SM-{1000 + idx}"
        existing = db.query(Product).filter(Product.sku == sku).first()
        if existing:
            products.append(existing)
            continue
        cat = categories[idx % len(categories)]
        sup = suppliers[idx % len(suppliers)]
        noun = PRODUCT_NOUNS[idx % len(PRODUCT_NOUNS)]
        series = f"X{(idx // len(PRODUCT_NOUNS)) + 1}-{100 + idx}"
        min_stock = rng.randint(25, 90)
        max_stock = min_stock * rng.randint(8, 14)
        reorder_qty = min_stock * 3
        price = round(rng.uniform(18.0, 950.0), 2)
        prod = Product(
            sku=sku,
            name=f"{noun} {series}",
            description=f"Demonstration industrial SKU for {cat.name.lower()} supplied by {sup.name}.",
            category_id=cat.id,
            supplier_id=sup.id,
            unit_price=price,
            minimum_stock=min_stock,
            reorder_quantity=reorder_qty,
            maximum_stock=max_stock,
            lead_time_days=max(2, int(round(sup.avg_delivery_time_days))),
            is_demo=True,
        )
        db.add(prod)
        db.flush()
        products.append(prod)

        # Allocate across 1 or 2 warehouses to get diverse statuses
        wh_primary = warehouses[idx % len(warehouses)]
        if idx % 19 == 0:
            stock_level = 0  # Out of Stock
        elif idx % 7 == 0:
            stock_level = rng.randint(4, max(5, min_stock - 2))  # Low Stock
        elif idx % 13 == 0:
            stock_level = max_stock + rng.randint(60, 280)  # Overstocked
        else:
            stock_level = rng.randint(min_stock + 20, int(max_stock * 0.78))

        inv = Inventory(
            product_id=prod.id,
            warehouse_id=wh_primary.id,
            current_stock=stock_level,
            reserved_stock=min(stock_level, rng.randint(0, 15)),
            last_restocked_at=now - timedelta(days=rng.randint(2, 28)),
            is_demo=True,
        )
        db.add(inv)
        db.flush()
        inventories.append(inv)

        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                product_id=prod.id,
                movement_type="inbound",
                quantity_delta=stock_level + 20,
                stock_after=stock_level + 20,
                reference_type="seed_po",
                reference_id=f"PO-INIT-{idx + 1}",
                notes="Demonstration initial warehouse allocation",
                is_demo=True,
            )
        )
        db.add(
            InventoryMovement(
                inventory_id=inv.id,
                product_id=prod.id,
                movement_type="outbound",
                quantity_delta=-20,
                stock_after=stock_level,
                reference_type="seed_dispatch",
                reference_id=f"SO-INIT-{idx + 1}",
                notes="Demonstration outbound fulfillment movement",
                is_demo=True,
            )
        )

    db.flush()

    # 5. Historical Sales (60 days for first 35 products + weekly samples for rest => >2,300 records)
    if db.query(Sale).count() < 500:
        sales_batch: list[Sale] = []
        for idx, prod in enumerate(products):
            wh = warehouses[idx % len(warehouses)]
            base_daily = rng.uniform(4.0, 26.0)
            days_list = range(60) if idx < 35 else range(0, 60, 5)
            for d_offset in days_list:
                s_date = today - timedelta(days=60 - d_offset)
                seasonal = 1.0 + 0.25 * math.sin((2 * math.pi * d_offset) / 14.0)
                weekend_factor = 0.72 if s_date.weekday() >= 5 else 1.08
                spike = 2.6 if (idx in {2, 11, 24} and d_offset == 55) else 1.0
                qty = max(1, int(round(base_daily * seasonal * weekend_factor * spike * rng.uniform(0.75, 1.25))))
                sales_batch.append(
                    Sale(
                        product_id=prod.id,
                        warehouse_id=wh.id,
                        sale_date=s_date,
                        quantity=qty,
                        revenue=round(qty * prod.unit_price, 2),
                        is_demo=True,
                    )
                )
        db.bulk_save_objects(sales_batch)
        db.flush()

    # 6. Purchase Orders (36)
    if db.query(PurchaseOrder).count() < 20:
        po_statuses = ["pending", "approved", "in_transit", "received"]
        for i in range(36):
            po_num = f"PO-2026-{1001 + i}"
            sup = suppliers[i % len(suppliers)]
            wh = warehouses[i % len(warehouses)]
            status = po_statuses[i % len(po_statuses)]
            ord_date = today - timedelta(days=rng.randint(1, 45))
            exp_date = ord_date + timedelta(days=int(round(sup.avg_delivery_time_days)))
            rec_date = exp_date if status == "received" else None
            prod = products[(i * 3) % len(products)]
            qty = prod.reorder_quantity
            total_amt = round(qty * prod.unit_price * 0.72, 2)
            po = PurchaseOrder(
                po_number=po_num,
                supplier_id=sup.id,
                warehouse_id=wh.id,
                status=status,
                order_date=ord_date,
                expected_date=exp_date,
                received_date=rec_date,
                total_amount=total_amt,
                notes="Demonstration replenishment order",
                is_demo=True,
            )
            db.add(po)
            db.flush()
            db.add(
                PurchaseOrderItem(
                    purchase_order_id=po.id,
                    product_id=prod.id,
                    quantity=qty,
                    unit_cost=round(prod.unit_price * 0.72, 2),
                    is_demo=True,
                )
            )

    # 7. Shipments (115) with real coordinates & items & events
    if db.query(Shipment).count() < 100:
        statuses = ["Pending", "Processing", "In Transit", "Delayed", "Delivered", "Cancelled"]
        weights = [12, 14, 34, 15, 35, 5]
        status_pool = []
        for s, w in zip(statuses, weights):
            status_pool.extend([s] * w)

        for i in range(115):
            code = f"SHP-{1001 + i}"
            sup = suppliers[i % len(suppliers)]
            wh = warehouses[i % len(warehouses)]
            o_lat = sup.latitude or 51.5074
            o_lon = sup.longitude or -0.1278
            o_city = sup.city or "London"
            o_country = sup.country or "United Kingdom"
            d_lat, d_lon = wh.latitude, wh.longitude
            dist = max(120.0, _haversine_km(o_lat, o_lon, d_lat, d_lon))

            st = status_pool[i % len(status_pool)]
            dispatch = now - timedelta(days=rng.randint(1, 22), hours=rng.randint(0, 12))
            transit_hours = max(12, int(round(dist / 58.0 + rng.uniform(6, 36))))
            expected_del = dispatch + timedelta(hours=transit_hours)
            actual_del = None
            if st == "Delivered":
                delay_hrs = rng.randint(-6, 18)
                actual_del = expected_del + timedelta(hours=delay_hrs)
            elif st == "Delayed":
                expected_del = now - timedelta(hours=rng.randint(4, 36))

            shp = Shipment(
                shipment_code=code,
                supplier_id=sup.id,
                warehouse_id=wh.id,
                origin_city=o_city,
                origin_country=o_country,
                origin_lat=o_lat,
                origin_lon=o_lon,
                destination_city=wh.city,
                destination_country=wh.country,
                destination_lat=d_lat,
                destination_lon=d_lon,
                route_waypoints=_interpolate_waypoints(o_lat, o_lon, d_lat, d_lon, steps=4),
                distance_km=dist,
                carrier=CARRIERS[i % len(CARRIERS)],
                status=st,
                dispatch_date=dispatch,
                expected_delivery=expected_del,
                actual_delivery=actual_del,
                notes="Demonstration freight shipment with stored route waypoints",
                is_demo=True,
            )
            db.add(shp)
            db.flush()

            prod = products[i % len(products)]
            db.add(
                ShipmentItem(
                    shipment_id=shp.id,
                    product_id=prod.id,
                    quantity=rng.randint(25, 220),
                    is_demo=True,
                )
            )
            db.add(
                ShipmentEvent(
                    shipment_id=shp.id,
                    event_time=dispatch,
                    location=f"{o_city}, {o_country}",
                    status="Dispatched",
                    description=f"Cargo tendered to {shp.carrier} at {o_city}.",
                    is_demo=True,
                )
            )
            if st in {"In Transit", "Delayed", "Delivered"}:
                db.add(
                    ShipmentEvent(
                        shipment_id=shp.id,
                        event_time=dispatch + timedelta(hours=max(4, transit_hours // 2)),
                        location="Regional Transit Corridor",
                        status=st,
                        description=(
                            "Customs/transit clearance delayed due to route congestion."
                            if st == "Delayed"
                            else f"In transit toward {wh.city} ({wh.code})."
                        ),
                        is_demo=True,
                    )
                )
            if st == "Delivered" and actual_del:
                db.add(
                    ShipmentEvent(
                        shipment_id=shp.id,
                        event_time=actual_del,
                        location=f"{wh.city}, {wh.country}",
                        status="Delivered",
                        description=f"Received and checked in at {wh.name}.",
                        is_demo=True,
                    )
                )

    db.commit()
    return {
        "seeded": True,
        "message": "Demonstration supply-chain dataset created.",
        "products": db.query(Product).count(),
        "suppliers": db.query(Supplier).count(),
        "warehouses": db.query(Warehouse).count(),
        "sales": db.query(Sale).count(),
        "shipments": db.query(Shipment).count(),
    }
