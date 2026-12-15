"""Inventory CRUD, Excel/CSV import-export, and sales endpoints."""
from datetime import datetime, timezone
from flask import Blueprint, Response, g, jsonify, request
from sqlalchemy import or_

from backend.auth import log_audit, require_auth
from backend.config import Config
from backend.excel_utils import (
    INVENTORY_COLUMNS,
    SALES_COLUMNS,
    build_csv_bytes,
    build_xlsx_bytes,
    parse_tabular_upload,
)
from backend.models import Product, SaleRecord, db

inventory_bp = Blueprint("inventory", __name__, url_prefix="/api")


def compute_kpis(products: list[Product]) -> dict:
    low_or_out = sum(1 for p in products if p.stock < p.reorder_threshold)
    total_value = sum(p.stock_value for p in products)
    total_units = sum(p.stock for p in products)
    categories = sorted({p.category for p in products})
    warehouses = sorted({p.warehouse for p in products})
    return {
        "active_skus": len(products),
        "low_and_out_of_stock": low_or_out,
        "warehouse_stock_value": total_value,
        "total_units": total_units,
        "low_stock_threshold": Config.LOW_STOCK_THRESHOLD,
        "categories": categories,
        "warehouses": warehouses,
    }


@inventory_bp.get("/inventory")
@require_auth("inventory:read")
def list_inventory():
    q = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    status_filter = (request.args.get("status") or "").strip()
    warehouse = (request.args.get("warehouse") or "").strip()
    low_stock_lt = request.args.get("low_stock_lt", type=int)

    all_products = Product.query.order_by(Product.id.asc()).all()
    query = Product.query

    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Product.sku.ilike(like),
                Product.name.ilike(like),
                Product.category.ilike(like),
                Product.warehouse.ilike(like),
            )
        )
    if category and category.lower() != "all":
        query = query.filter(Product.category.ilike(category))
    if warehouse and warehouse.lower() != "all":
        query = query.filter(Product.warehouse.ilike(warehouse))

    items = query.order_by(Product.id.asc()).all()
    if low_stock_lt is not None:
        items = [p for p in items if p.stock < low_stock_lt]
    if status_filter and status_filter.lower() != "all":
        items = [p for p in items if p.stock_status.lower() == status_filter.lower()]

    return jsonify(
        {
            "items": [p.to_dict() for p in items],
            "kpis": compute_kpis(all_products),
            "filtered_count": len(items),
        }
    )


@inventory_bp.get("/inventory/<sku>")
@require_auth("inventory:read")
def get_inventory_item(sku: str):
    product = Product.query.filter(Product.sku.ilike(sku.strip())).first()
    if not product:
        return jsonify({"error": "not_found", "message": f"SKU '{sku}' not found."}), 404
    return jsonify({"item": product.to_dict()})


@inventory_bp.post("/inventory")
@require_auth("inventory:create")
def create_inventory_item():
    data = request.get_json(silent=True) or {}
    sku = (data.get("sku") or "").strip().upper()
    name = (data.get("name") or "").strip()
    category = (data.get("category") or "Shirts").strip()
    warehouse = (data.get("warehouse") or "Gurugram Hub").strip()

    if not sku or not name:
        return jsonify({"error": "validation_error", "message": "Both 'sku' and 'name' are required."}), 400

    if Product.query.filter_by(sku=sku).first():
        return jsonify({"error": "duplicate_sku", "message": f"SKU '{sku}' already exists."}), 409

    try:
        unit_price = int(float(data.get("unit_price", 2990)))
        stock = int(float(data.get("stock", 0)))
        threshold = int(float(data.get("reorder_threshold", Config.LOW_STOCK_THRESHOLD)))
    except (TypeError, ValueError):
        return jsonify({"error": "validation_error", "message": "Numeric fields unit_price, stock, reorder_threshold must be valid numbers."}), 400

    if unit_price < 0 or stock < 0 or threshold < 0:
        return jsonify({"error": "validation_error", "message": "Prices and stock counts cannot be negative."}), 400

    product = Product(
        sku=sku,
        name=name,
        category=category,
        warehouse=warehouse,
        unit_price=unit_price,
        stock=stock,
        reorder_threshold=threshold,
        brand=data.get("brand") or Config.BRAND_NAME,
        shopify_product_id=data.get("shopify_product_id"),
    )
    db.session.add(product)
    db.session.commit()
    log_audit("CREATE_SKU", sku, "SUCCESS", f"Created {name} ({stock} units @ ₹{unit_price}).")
    return jsonify({"item": product.to_dict(), "message": f"Created SKU {sku}."}), 201


@inventory_bp.route("/inventory/<sku>", methods=["PATCH", "PUT"])
@require_auth("inventory:update")
def update_inventory_item(sku: str):
    product = Product.query.filter(Product.sku.ilike(sku.strip())).first()
    if not product:
        return jsonify({"error": "not_found", "message": f"SKU '{sku}' not found."}), 404

    data = request.get_json(silent=True) or {}
    if "delta_stock" in data:
        try:
            delta = int(float(data["delta_stock"]))
        except (TypeError, ValueError):
            return jsonify({"error": "validation_error", "message": "delta_stock must be an integer."}), 400
        new_stock = product.stock + delta
        if new_stock < 0:
            return jsonify({"error": "validation_error", "message": "Stock cannot become negative."}), 400
        product.stock = new_stock

    if "stock" in data:
        try:
            new_stock = int(float(data["stock"]))
        except (TypeError, ValueError):
            return jsonify({"error": "validation_error", "message": "stock must be an integer."}), 400
        if new_stock < 0:
            return jsonify({"error": "validation_error", "message": "Stock cannot become negative."}), 400
        product.stock = new_stock

    if "unit_price" in data:
        try:
            price = int(float(data["unit_price"]))
        except (TypeError, ValueError):
            return jsonify({"error": "validation_error", "message": "unit_price must be an integer."}), 400
        if price < 0:
            return jsonify({"error": "validation_error", "message": "unit_price cannot be negative."}), 400
        product.unit_price = price

    for field in ("name", "category", "warehouse"):
        if field in data and str(data[field]).strip():
            setattr(product, field, str(data[field]).strip())

    if "reorder_threshold" in data:
        product.reorder_threshold = max(0, int(float(data["reorder_threshold"])))

    product.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    log_audit("UPDATE_SKU", product.sku, "SUCCESS", f"Stock={product.stock}, Price=₹{product.unit_price}.")
    return jsonify({"item": product.to_dict(), "message": f"Updated SKU {product.sku}."})


@inventory_bp.delete("/inventory/<sku>")
@require_auth("inventory:delete")
def delete_inventory_item(sku: str):
    product = Product.query.filter(Product.sku.ilike(sku.strip())).first()
    if not product:
        return jsonify({"error": "not_found", "message": f"SKU '{sku}' not found."}), 404

    deleted_sku = product.sku
    db.session.delete(product)
    db.session.commit()
    log_audit("DELETE_SKU", deleted_sku, "SUCCESS", "Removed SKU from catalog.")
    return jsonify({"deleted_sku": deleted_sku, "message": f"Deleted SKU {deleted_sku}."})


@inventory_bp.post("/inventory/upload")
@require_auth("inventory:upload")
def upload_inventory_file():
    if "file" not in request.files:
        return jsonify({"error": "missing_file", "message": "Attach a .xlsx or .csv file under form field 'file'."}), 400

    uploaded = request.files["file"]
    filename = uploaded.filename or "upload.csv"
    raw = uploaded.read()
    if not raw:
        return jsonify({"error": "empty_file", "message": "Uploaded file is empty."}), 400

    try:
        rows, file_kind = parse_tabular_upload(filename, raw)
    except ValueError as exc:
        return jsonify({"error": "invalid_file", "message": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": "parse_error", "message": f"Failed to parse {filename}: {exc}"}), 400

    if not rows:
        return jsonify({"error": "empty_rows", "message": "No data rows found in uploaded file."}), 400

    created_count = 0
    updated_count = 0
    sales_count = 0
    errors = []

    is_sales_file = "order_ref" in rows[0] or "quantity" in rows[0]

    for idx, row in enumerate(rows, start=2):
        try:
            if is_sales_file:
                order_ref = str(row.get("order_ref") or f"ORD-IMP-{idx}").strip()
                sku = str(row.get("sku") or "").strip().upper()
                qty = int(float(row.get("quantity") or 0))
                if not sku or qty <= 0:
                    raise ValueError("Missing sku or non-positive quantity.")
                product = Product.query.filter_by(sku=sku).first()
                if not product:
                    raise ValueError(f"Unknown SKU '{sku}'.")
                if SaleRecord.query.filter_by(order_ref=order_ref).first():
                    continue
                unit_price = int(float(row.get("unit_price") or product.unit_price))
                sale = SaleRecord(
                    order_ref=order_ref,
                    sku=sku,
                    quantity=qty,
                    unit_price=unit_price,
                    total_amount=qty * unit_price,
                    channel=str(row.get("channel") or "D2C Web").strip(),
                    warehouse=str(row.get("warehouse") or product.warehouse).strip(),
                    quarter=str(row.get("quarter") or "Q4").strip(),
                )
                product.stock = max(0, product.stock - qty)
                db.session.add(sale)
                sales_count += 1
            else:
                sku = str(row.get("sku") or "").strip().upper()
                if not sku:
                    raise ValueError("Missing SKU.")
                existing = Product.query.filter_by(sku=sku).first()
                if existing:
                    if row.get("name"):
                        existing.name = str(row["name"]).strip()
                    if row.get("category"):
                        existing.category = str(row["category"]).strip()
                    if row.get("warehouse"):
                        existing.warehouse = str(row["warehouse"]).strip()
                    if row.get("unit_price") not in (None, ""):
                        existing.unit_price = max(0, int(float(row["unit_price"])))
                    if row.get("stock") not in (None, ""):
                        existing.stock = max(0, int(float(row["stock"])))
                    elif row.get("restock_qty") not in (None, ""):
                        existing.stock += max(0, int(float(row["restock_qty"])))
                    if row.get("reorder_threshold") not in (None, ""):
                        existing.reorder_threshold = max(0, int(float(row["reorder_threshold"])))
                    existing.updated_at = datetime.now(timezone.utc)
                    updated_count += 1
                else:
                    name = str(row.get("name") or f"Blackberrys Item {sku}").strip()
                    category = str(row.get("category") or "Shirts").strip()
                    warehouse = str(row.get("warehouse") or "Gurugram Hub").strip()
                    unit_price = max(0, int(float(row.get("unit_price") or 2990)))
                    stock = max(0, int(float(row.get("stock") or 0)))
                    threshold = max(0, int(float(row.get("reorder_threshold") or Config.LOW_STOCK_THRESHOLD)))
                    db.session.add(
                        Product(
                            sku=sku,
                            name=name,
                            category=category,
                            warehouse=warehouse,
                            unit_price=unit_price,
                            stock=stock,
                            reorder_threshold=threshold,
                            brand=Config.BRAND_NAME,
                        )
                    )
                    created_count += 1
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    db.session.commit()
    summary = f"Processed {filename} ({file_kind.upper()}): created={created_count}, updated={updated_count}, sales={sales_count}."
    log_audit("EXCEL_UPLOAD", filename, "SUCCESS", summary)
    return jsonify(
        {
            "filename": filename,
            "format": file_kind,
            "created": created_count,
            "updated": updated_count,
            "sales_imported": sales_count,
            "errors": errors,
            "message": summary,
        }
    )


@inventory_bp.get("/inventory/export")
@require_auth("inventory:export")
def export_inventory_or_sales():
    fmt = (request.args.get("format") or "csv").strip().lower()
    scope = (request.args.get("scope") or "inventory").strip().lower()
    quarter = (request.args.get("quarter") or "").strip().upper()
    low_stock_lt = request.args.get("low_stock_lt", type=int)

    if scope == "sales":
        q = SaleRecord.query.order_by(SaleRecord.sold_at.desc())
        if quarter:
            q = q.filter(SaleRecord.quarter == quarter)
        rows = [s.to_dict() for s in q.all()]
        columns = SALES_COLUMNS
        base_name = f"blackberrys_sales_{quarter.lower() if quarter else 'all'}"
        sheet_name = "Sales"
    else:
        products = Product.query.order_by(Product.id.asc()).all()
        if low_stock_lt is not None:
            products = [p for p in products if p.stock < low_stock_lt]
        rows = [p.to_dict() for p in products]
        columns = INVENTORY_COLUMNS
        base_name = "blackberrys_inventory"
        sheet_name = "Inventory"

    if fmt == "xlsx":
        payload = build_xlsx_bytes(rows, columns, sheet_name=sheet_name)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ext = "xlsx"
    else:
        payload = build_csv_bytes(rows, columns)
        mime = "text/csv; charset=utf-8"
        ext = "csv"

    filename = f"{base_name}.{ext}"
    log_audit("EXPORT_DATA", filename, "SUCCESS", f"Exported {len(rows)} rows as {ext.upper()}.")
    return Response(
        payload,
        mimetype=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@inventory_bp.get("/sales")
@require_auth("sales:read")
def list_sales():
    quarter = (request.args.get("quarter") or "").strip().upper()
    query = SaleRecord.query.order_by(SaleRecord.sold_at.desc())
    if quarter:
        query = query.filter(SaleRecord.quarter == quarter)
    sales = query.all()
    total_revenue = sum(s.total_amount for s in sales)
    total_units_sold = sum(s.quantity for s in sales)
    return jsonify(
        {
            "sales": [s.to_dict() for s in sales],
            "summary": {
                "total_orders": len(sales),
                "total_revenue": total_revenue,
                "total_units_sold": total_units_sold,
                "currency": "INR",
            },
        }
    )


@inventory_bp.post("/sales")
@require_auth("sales:create")
def create_sale():
    data = request.get_json(silent=True) or {}
    sku = (data.get("sku") or "").strip().upper()
    qty = int(float(data.get("quantity") or 0))
    if not sku or qty <= 0:
        return jsonify({"error": "validation_error", "message": "Valid 'sku' and positive 'quantity' required."}), 400

    product = Product.query.filter_by(sku=sku).first()
    if not product:
        return jsonify({"error": "not_found", "message": f"SKU '{sku}' not found."}), 404
    if product.stock < qty:
        return jsonify({"error": "insufficient_stock", "message": f"Only {product.stock} units available for {sku}."}), 400

    order_ref = data.get("order_ref") or f"ORD-BB-{int(datetime.now(timezone.utc).timestamp())}"
    sale = SaleRecord(
        order_ref=order_ref,
        sku=sku,
        quantity=qty,
        unit_price=product.unit_price,
        total_amount=qty * product.unit_price,
        channel=data.get("channel") or "D2C Web",
        warehouse=data.get("warehouse") or product.warehouse,
        quarter=data.get("quarter") or "Q4",
    )
    product.stock -= qty
    db.session.add(sale)
    db.session.commit()
    log_audit("RECORD_SALE", sku, "SUCCESS", f"Order {order_ref}: {qty} units (₹{sale.total_amount}).")
    return jsonify({"sale": sale.to_dict(), "updated_product": product.to_dict()}), 201
