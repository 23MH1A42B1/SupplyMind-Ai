import csv
from datetime import date, datetime, timedelta, timezone
import io
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ml.stockout_predictor import predict_stockout_risks
from app.ml.supplier_risk_predictor import predict_supplier_risks
from app.models.intelligence import Anomaly, WeatherObservation
from app.models.logistics import Shipment
from app.models.supply_chain import Category, Inventory, Product, Sale, Supplier, Warehouse


def generate_report_data(
    db: Session,
    report_type: str,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    product_id: Optional[int] = None,
    supplier_id: Optional[int] = None,
) -> dict[str, Any]:
    s_date = start_date or (date.today() - timedelta(days=30))
    e_date = end_date or date.today()
    title_map = {
        "inventory": "Inventory Valuation & Stock Status Report",
        "demand": "Demand & Sales Performance Report",
        "stockout": "Stockout Risk & Replenishment Report",
        "shipments": "Shipment Performance & Delivery Report",
        "suppliers": "Supplier Performance & SLA Report",
        "weather": "Weather Observations & Route Impact Report",
        "anomalies": "Operational Anomaly Detection Report",
        "overall": "Executive Supply Chain Performance Report",
    }
    title = title_map.get(report_type, "SupplyMind AI Operational Report")
    columns: list[str] = []
    rows: list[list[Any]] = []

    if report_type == "inventory":
        columns = ["SKU", "Product", "Category", "Warehouse", "Stock", "Min Stock", "Unit Price ($)", "Total Value ($)", "Status"]
        q = (
            db.query(Product, Category.name, Warehouse.code, Inventory.current_stock)
            .join(Category, Category.id == Product.category_id)
            .join(Inventory, Inventory.product_id == Product.id)
            .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        )
        if product_id:
            q = q.filter(Product.id == product_id)
        if supplier_id:
            q = q.filter(Product.supplier_id == supplier_id)
        for p, cat_name, wh_code, stock in q.order_by(Product.sku.asc()).all():
            status = (
                "Out of Stock" if stock == 0 else
                "Low Stock" if stock <= p.minimum_stock else
                "Overstocked" if stock > p.maximum_stock else
                "In Stock"
            )
            rows.append([
                p.sku, p.name, cat_name, wh_code, stock, p.minimum_stock,
                round(p.unit_price, 2), round(p.unit_price * stock, 2), status,
            ])

    elif report_type == "demand":
        columns = ["SKU", "Product", "Total Units Sold", "Total Revenue ($)", "Avg Daily Units"]
        q = (
            db.query(Product.sku, Product.name, func.sum(Sale.quantity), func.sum(Sale.revenue))
            .join(Sale, Sale.product_id == Product.id)
            .filter(Sale.sale_date >= s_date, Sale.sale_date <= e_date)
        )
        if product_id:
            q = q.filter(Product.id == product_id)
        if supplier_id:
            q = q.filter(Product.supplier_id == supplier_id)
        days_span = max(1, (e_date - s_date).days + 1)
        for sku, name, qty, rev in q.group_by(Product.id, Product.sku, Product.name).order_by(func.sum(Sale.quantity).desc()).all():
            rows.append([sku, name, int(qty or 0), round(float(rev or 0), 2), round(float(qty or 0) / days_span, 2)])

    elif report_type == "stockout":
        columns = ["SKU", "Product", "Current Stock", "Min Stock", "Risk Level", "Probability", "Est. Days Cover", "Suggested Reorder Qty"]
        preds = predict_stockout_risks(db)["predictions"]
        for p in preds:
            if product_id and p["product_id"] != product_id:
                continue
            rows.append([
                p["sku"], p["product_name"], p["current_stock"], p["minimum_stock"],
                p["risk_level"], f"{int(p['stockout_probability'] * 100)}%",
                p["estimated_days_until_stockout"], p["suggested_reorder_quantity"],
            ])

    elif report_type == "shipments":
        columns = ["Shipment Code", "Origin", "Destination", "Carrier", "Status", "Distance (km)", "Expected Delivery", "Actual Delivery"]
        q = db.query(Shipment)
        if supplier_id:
            q = q.filter(Shipment.supplier_id == supplier_id)
        for s in q.order_by(Shipment.expected_delivery.desc()).all():
            rows.append([
                s.shipment_code,
                f"{s.origin_city}, {s.origin_country}",
                f"{s.destination_city}, {s.destination_country}",
                s.carrier,
                s.status,
                s.distance_km or "-",
                s.expected_delivery.strftime("%Y-%m-%d %H:%M"),
                s.actual_delivery.strftime("%Y-%m-%d %H:%M") if s.actual_delivery else "-",
            ])

    elif report_type == "suppliers":
        columns = ["Code", "Supplier", "Country", "On-Time (%)", "Fulfillment (%)", "Quality", "Avg Lead (d)", "Delays", "Predicted Risk"]
        risk_map = {r["supplier_id"]: r for r in predict_supplier_risks(db)["predictions"]}
        q = db.query(Supplier)
        if supplier_id:
            q = q.filter(Supplier.id == supplier_id)
        for sup in q.order_by(Supplier.name.asc()).all():
            r = risk_map.get(sup.id, {})
            rows.append([
                sup.supplier_code, sup.name, sup.country or "-",
                sup.on_time_delivery_rate, sup.order_fulfillment_rate, sup.quality_score,
                sup.avg_delivery_time_days, sup.historical_delays,
                f"{r.get('risk_category', 'Low')} ({r.get('risk_score', 0)})",
            ])

    elif report_type == "weather":
        columns = ["Location", "Observed At (UTC)", "Temp (°C)", "Precip (mm)", "Wind (km/h)", "Condition", "Provider"]
        obs = db.query(WeatherObservation).order_by(WeatherObservation.observed_at.desc()).limit(100).all()
        for o in obs:
            rows.append([
                o.location_name,
                o.observed_at.strftime("%Y-%m-%d %H:%M"),
                o.temperature_c,
                o.precipitation_mm,
                o.wind_speed_kmh,
                o.condition_label,
                o.provider,
            ])

    elif report_type == "anomalies":
        columns = ["Code", "Entity", "Type", "Detected Value", "Expected Range", "Severity", "Status", "Detected At"]
        for a in db.query(Anomaly).order_by(Anomaly.detected_at.desc()).all():
            rows.append([
                a.anomaly_code, a.entity_label, a.anomaly_type, a.detected_value,
                a.expected_range, a.severity, a.status, a.detected_at.strftime("%Y-%m-%d %H:%M"),
            ])

    else:  # overall
        columns = ["Metric", "Current Value", "Category", "Notes"]
        total_products = db.query(Product).count()
        total_units = int(db.query(func.coalesce(func.sum(Inventory.current_stock), 0)).scalar() or 0)
        inv_val = float(
            db.query(func.coalesce(func.sum(Inventory.current_stock * Product.unit_price), 0.0))
            .join(Product, Product.id == Inventory.product_id)
            .scalar() or 0.0
        )
        total_shipments = db.query(Shipment).count()
        delayed_shipments = db.query(Shipment).filter(Shipment.status == "Delayed").count()
        suppliers_cnt = db.query(Supplier).count()
        open_anoms = db.query(Anomaly).filter(Anomaly.status == "open").count()
        rows = [
            ["Total Catalog Products", total_products, "Inventory", "Active SKUs across warehouses"],
            ["Total Inventory Units", total_units, "Inventory", "On-hand physical units"],
            ["Total Inventory Valuation ($)", round(inv_val, 2), "Inventory", "Unit price × current stock"],
            ["Total Shipments", total_shipments, "Logistics", "All tracked shipments"],
            ["Delayed Shipments", delayed_shipments, "Logistics", "Shipments currently flagged Delayed"],
            ["Active Suppliers", suppliers_cnt, "Suppliers", "Qualified global suppliers"],
            ["Open Operational Anomalies", open_anoms, "Intelligence", "Flagged by Isolation Forest"],
        ]

    return {
        "report_type": report_type,
        "title": title,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "filters": {
            "start_date": s_date.isoformat(),
            "end_date": e_date.isoformat(),
            "product_id": product_id,
            "supplier_id": supplier_id,
        },
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
    }


def export_report_csv(report: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(report["columns"])
    writer.writerows(report["rows"])
    return buf.getvalue().encode("utf-8")


def export_report_pdf(report: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(letter), topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(f"<b>SupplyMind AI — {report['title']}</b>", styles["Title"]),
        Paragraph(
            f"Generated: {report['generated_at']} | Date Filter: {report['filters']['start_date']} to {report['filters']['end_date']} | Rows: {report['row_count']}",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    table_data = [report["columns"]] + [
        [str(cell)[:42] for cell in row] for row in report["rows"][:120]
    ]
    if len(table_data) == 1:
        table_data.append(["No records matched selected filters"] + [""] * (len(report["columns"]) - 1))

    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()
