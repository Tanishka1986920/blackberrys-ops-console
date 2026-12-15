"""Agentic JSON serving endpoints, agent authentication flow, and discovery manifest."""
from datetime import datetime, timezone
from flask import Blueprint, g, jsonify, request

from backend.auth import authenticate_agent_api_key, create_access_token, log_audit, require_auth
from backend.config import Config, ROLE_PERMISSIONS
from backend.models import Product, SaleRecord, db

agent_bp = Blueprint("agent", __name__)


@agent_bp.get("/.well-known/agent-catalog.json")
def agent_discovery_manifest():
    """Public discovery manifest telling AI agents how to authenticate and consume JSON endpoints."""
    base_url = request.host_url.rstrip("/")
    return jsonify(
        {
            "protocol": "blackberrys-agentic-commerce/v1",
            "brand": Config.BRAND_NAME,
            "source_url": Config.BRAND_URL,
            "auth": {
                "login_endpoint": f"{base_url}/api/agent/auth/login",
                "methods": ["Bearer JWT (from /api/agent/auth/login)", "X-Agent-API-Key header"],
                "roles": ["agent_admin", "agent_operator", "agent_reader"],
            },
            "endpoints": {
                "catalog": f"{base_url}/api/agent/v1/catalog",
                "inventory": f"{base_url}/api/agent/v1/inventory",
                "sales": f"{base_url}/api/agent/v1/sales",
                "schema": f"{base_url}/api/agent/v1/schema",
            },
            "mcp_server": {
                "transport": ["stdio", "http-jsonrpc"],
                "http_endpoint": "http://127.0.0.1:8001/mcp",
                "tools": [
                    "list_inventory",
                    "get_product",
                    "create_product",
                    "update_stock",
                    "delete_product",
                    "get_sales_summary",
                    "record_sale",
                    "run_prompt_command",
                    "export_inventory_report",
                ],
            },
        }
    )


@agent_bp.post("/api/agent/auth/login")
def agent_login():
    """Authenticate an AI agent via agent_id + api_key and issue a scoped Agent JWT."""
    data = request.get_json(silent=True) or {}
    agent_id = (data.get("agent_id") or "").strip()
    api_key = (data.get("api_key") or "").strip()

    if not api_key:
        return jsonify({"error": "missing_api_key", "message": "Provide 'api_key' (and optionally 'agent_id')."}), 400

    client = authenticate_agent_api_key(api_key, agent_id or None)
    if not client:
        return jsonify({"error": "invalid_agent_credentials", "message": "Invalid agent_id or api_key."}), 401

    token = create_access_token(
        subject=client.agent_id,
        actor_type="agent",
        role=client.role,
        display_name=client.name,
        expires_hours=8,
    )
    g.current_actor = {"actor_id": client.agent_id, "actor_type": "agent", "role": client.role}
    log_audit("AGENT_LOGIN", client.agent_id, "SUCCESS", f"Agent authenticated with role '{client.role}'.")

    return jsonify(
        {
            "access_token": token,
            "token_type": "Bearer",
            "expires_in_seconds": 8 * 3600,
            "agent": client.to_dict(),
            "permissions": sorted(ROLE_PERMISSIONS.get(client.role, set())),
        }
    )


@agent_bp.get("/api/agent/v1/schema")
def agent_json_schema():
    """Return structured schema of the agentic catalog & inventory APIs."""
    return jsonify(
        {
            "schema_version": "1.0.0",
            "entities": {
                "Product": {
                    "required": ["sku", "name", "category", "warehouse", "unit_price", "stock"],
                    "properties": {
                        "sku": {"type": "string", "example": "BB-BLZ-042"},
                        "name": {"type": "string"},
                        "category": {"type": "string"},
                        "warehouse": {"type": "string"},
                        "unit_price": {"type": "integer", "currency": "INR"},
                        "stock": {"type": "integer", "minimum": 0},
                        "status": {"type": "string", "enum": ["In Stock", "Low Stock", "Out of Stock"]},
                    },
                },
                "SaleRecord": {
                    "required": ["order_ref", "sku", "quantity", "total_amount", "channel", "quarter"],
                },
            },
        }
    )


@agent_bp.get("/api/agent/v1/catalog")
@require_auth("inventory:read")
def agent_catalog():
    """Clean, machine-readable JSON catalog for AI agents."""
    products = Product.query.order_by(Product.id.asc()).all()
    category = (request.args.get("category") or "").strip()
    warehouse = (request.args.get("warehouse") or "").strip()
    status = (request.args.get("status") or "").strip()

    if category:
        products = [p for p in products if p.category.lower() == category.lower()]
    if warehouse:
        products = [p for p in products if p.warehouse.lower() == warehouse.lower()]
    if status:
        products = [p for p in products if p.stock_status.lower() == status.lower()]

    return jsonify(
        {
            "agent_protocol": "blackberrys-agentic-v1",
            "brand": Config.BRAND_NAME,
            "currency": "INR",
            "authenticated_actor": g.current_actor,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "sku_count": len(products),
                "total_units": sum(p.stock for p in products),
                "total_stock_value": sum(p.stock_value for p in products),
                "low_or_out_of_stock_skus": [p.sku for p in products if p.stock < p.reorder_threshold],
            },
            "catalog": [p.to_dict() for p in products],
        }
    )


@agent_bp.get("/api/agent/v1/inventory")
@require_auth("inventory:read")
def agent_list_inventory():
    products = Product.query.order_by(Product.id.asc()).all()
    return jsonify(
        {
            "authenticated_actor": g.current_actor,
            "count": len(products),
            "inventory": [p.to_dict() for p in products],
        }
    )


@agent_bp.post("/api/agent/v1/inventory")
@require_auth("inventory:create")
def agent_create_inventory():
    data = request.get_json(silent=True) or {}
    sku = (data.get("sku") or "").strip().upper()
    name = (data.get("name") or "").strip()
    if not sku or not name:
        return jsonify({"error": "validation_error", "message": "Both 'sku' and 'name' are required."}), 400
    if Product.query.filter_by(sku=sku).first():
        return jsonify({"error": "duplicate_sku", "message": f"SKU '{sku}' already exists."}), 409

    product = Product(
        sku=sku,
        name=name,
        category=(data.get("category") or "Shirts").strip(),
        warehouse=(data.get("warehouse") or "Gurugram Hub").strip(),
        unit_price=max(0, int(float(data.get("unit_price", 2990)))),
        stock=max(0, int(float(data.get("stock", 0)))),
        reorder_threshold=max(0, int(float(data.get("reorder_threshold", Config.LOW_STOCK_THRESHOLD)))),
        brand=Config.BRAND_NAME,
    )
    db.session.add(product)
    db.session.commit()
    log_audit("AGENT_CREATE_SKU", sku, "SUCCESS", f"Agent created {sku}.")
    return jsonify({"status": "created", "item": product.to_dict()}), 201


@agent_bp.patch("/api/agent/v1/inventory/<sku>")
@require_auth("inventory:update")
def agent_update_inventory(sku: str):
    product = Product.query.filter(Product.sku.ilike(sku.strip())).first()
    if not product:
        return jsonify({"error": "not_found", "message": f"SKU '{sku}' not found."}), 404

    data = request.get_json(silent=True) or {}
    if "delta_stock" in data:
        new_stock = product.stock + int(float(data["delta_stock"]))
        if new_stock < 0:
            return jsonify({"error": "validation_error", "message": "Stock cannot become negative."}), 400
        product.stock = new_stock
    if "stock" in data:
        product.stock = max(0, int(float(data["stock"])))
    if "unit_price" in data:
        product.unit_price = max(0, int(float(data["unit_price"])))
    product.updated_at = datetime.now(timezone.utc)
    db.session.commit()
    log_audit("AGENT_UPDATE_SKU", product.sku, "SUCCESS", f"Stock={product.stock}.")
    return jsonify({"status": "updated", "item": product.to_dict()})


@agent_bp.delete("/api/agent/v1/inventory/<sku>")
@require_auth("inventory:delete")
def agent_delete_inventory(sku: str):
    product = Product.query.filter(Product.sku.ilike(sku.strip())).first()
    if not product:
        return jsonify({"error": "not_found", "message": f"SKU '{sku}' not found."}), 404
    deleted = product.sku
    db.session.delete(product)
    db.session.commit()
    log_audit("AGENT_DELETE_SKU", deleted, "SUCCESS", "Agent deleted SKU.")
    return jsonify({"status": "deleted", "deleted_sku": deleted})


@agent_bp.get("/api/agent/v1/sales")
@require_auth("sales:read")
def agent_sales():
    quarter = (request.args.get("quarter") or "").strip().upper()
    q = SaleRecord.query.order_by(SaleRecord.sold_at.desc())
    if quarter:
        q = q.filter(SaleRecord.quarter == quarter)
    sales = q.all()
    return jsonify(
        {
            "authenticated_actor": g.current_actor,
            "currency": "INR",
            "total_orders": len(sales),
            "total_revenue": sum(s.total_amount for s in sales),
            "total_units_sold": sum(s.quantity for s in sales),
            "sales": [s.to_dict() for s in sales],
        }
    )
