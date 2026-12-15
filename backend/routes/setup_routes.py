"""Phase 4 Setup Prompt & Workflow endpoint (generates Base E-Commerce + Agentic JSON artifacts)."""
import importlib.util
from pathlib import Path
from datetime import datetime, timezone
from flask import Blueprint, current_app, g, jsonify, request

from backend.auth import log_audit, require_auth
from backend.config import Config
from backend.models import Product

setup_bp = Blueprint("setup", __name__, url_prefix="/api/setup")


def _load_mcp_handler():
    mcp_server_path = Path(__file__).resolve().parent.parent.parent / "mcp-server" / "server.py"
    spec = importlib.util.spec_from_file_location("blackberrys_mcp_bridge", str(mcp_server_path))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod.handle_jsonrpc_request


def generate_dual_site_bundle(brand_name: str, brand_url: str, products: list[Product], backend_url: str) -> dict:
    """Produce both (1) Base E-Commerce / Shopify setup bundle and (2) Agentic JSON site manifest."""
    slug = "".join(ch.lower() if ch.isalnum() else "-" for ch in brand_name).strip("-") or "brand"

    shopify_products = [
        {
            "title": p.name,
            "vendor": brand_name,
            "product_type": p.category,
            "status": "active" if p.stock > 0 else "draft",
            "variants": [
                {
                    "sku": p.sku,
                    "price": f"{p.unit_price:.2f}",
                    "inventory_quantity": p.stock,
                    "inventory_management": "shopify",
                    "fulfillment_service": p.warehouse,
                }
            ],
        }
        for p in products
    ]

    base_site_bundle = {
        "target": "Shopify Admin / Custom Admin Ops Console",
        "brand_name": brand_name,
        "source_brand_url": brand_url,
        "admin_console_url": backend_url,
        "store_handle": f"{slug}-d2c-admin",
        "shopify_product_payloads": shopify_products,
        "database_summary": {
            "sku_count": len(products),
            "total_units": sum(p.stock for p in products),
            "categories": sorted({p.category for p in products}),
            "warehouses": sorted({p.warehouse for p in products}),
        },
    }

    agentic_site_bundle = {
        "protocol": f"{slug}-agentic-commerce/v1",
        "discovery_url": f"{backend_url}/.well-known/agent-catalog.json",
        "auth_login_url": f"{backend_url}/api/agent/auth/login",
        "json_endpoints": {
            "catalog": f"{backend_url}/api/agent/v1/catalog",
            "inventory": f"{backend_url}/api/agent/v1/inventory",
            "sales": f"{backend_url}/api/agent/v1/sales",
            "schema": f"{backend_url}/api/agent/v1/schema",
        },
        "mcp_server": {
            "http_endpoint": "http://127.0.0.1:8001/mcp",
            "stdio_command": ["python", "-m", "mcp_server.server", "--transport", "stdio"],
        },
        "sample_catalog_preview": [p.to_dict() for p in products[:4]],
    }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "brand_name": brand_name,
        "brand_url": brand_url,
        "base_ecommerce_site": base_site_bundle,
        "agentic_json_site": agentic_site_bundle,
    }


@setup_bp.post("/generate")
@require_auth("setup:run")
def run_setup_workflow():
    data = request.get_json(silent=True) or {}
    brand_name = (data.get("brand_name") or Config.BRAND_NAME).strip()
    brand_url = (data.get("brand_url") or Config.BRAND_URL).strip()
    backend_url = (data.get("backend_url") or request.host_url.rstrip("/")).strip()

    products = Product.query.order_by(Product.id.asc()).all()
    bundle = generate_dual_site_bundle(brand_name, brand_url, products, backend_url)

    log_audit("SETUP_WORKFLOW", brand_url, "SUCCESS", f"Generated base + agentic bundles for {brand_name}.")
    return jsonify(bundle)


@setup_bp.post("/mcp-rpc")
def mcp_rpc_bridge():
    """
    In-process MCP JSON-RPC 2.0 bridge so single-port deployments and the UI
    MCP Playground can invoke the exact mcp-server handler with full RBAC enforcement.
    """
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid JSON-RPC payload."}}), 400

    handle_jsonrpc_request = _load_mcp_handler()
    headers = {k: v for k, v in request.headers.items()}
    local_client = current_app.test_client()
    reply = handle_jsonrpc_request(payload, headers=headers, local_client=local_client)
    if reply is None:
        return ("", 204)
    status = 200
    if "error" in reply:
        code = reply["error"].get("code")
        if code == -32001:
            status = 401
        elif code == -32003:
            status = 403
    return jsonify(reply), status

