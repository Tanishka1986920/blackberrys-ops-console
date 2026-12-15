"""MCP tool definitions and backend API execution handlers."""
import os
from typing import Any, Optional
import httpx

TOOL_DEFINITIONS = [
    {
        "name": "list_inventory",
        "description": "List Blackberrys products and stock levels with optional category, warehouse, or status filters.",
        "required_permission": "inventory:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "q": {"type": "string", "description": "Search query across SKU, product name, or warehouse"},
                "category": {"type": "string", "description": "Filter by category (e.g., Blazers, Chinos, Shirts, Suits)"},
                "status": {"type": "string", "description": "Filter by status: In Stock, Low Stock, Out of Stock"},
                "low_stock_lt": {"type": "integer", "description": "Return items with stock strictly less than this threshold"},
            },
        },
    },
    {
        "name": "get_product",
        "description": "Retrieve full inventory and pricing details for a single SKU.",
        "required_permission": "inventory:read",
        "inputSchema": {
            "type": "object",
            "required": ["sku"],
            "properties": {
                "sku": {"type": "string", "description": "Product SKU (e.g., BB-BLZ-042)"},
            },
        },
    },
    {
        "name": "create_product",
        "description": "Add a new SKU to the Blackberrys inventory database.",
        "required_permission": "inventory:create",
        "inputSchema": {
            "type": "object",
            "required": ["sku", "name", "unit_price", "stock"],
            "properties": {
                "sku": {"type": "string"},
                "name": {"type": "string"},
                "category": {"type": "string", "default": "Shirts"},
                "warehouse": {"type": "string", "default": "Gurugram Hub"},
                "unit_price": {"type": "integer"},
                "stock": {"type": "integer"},
            },
        },
    },
    {
        "name": "update_stock",
        "description": "Restock (delta_stock) or set absolute stock/unit_price for an existing SKU.",
        "required_permission": "inventory:update",
        "inputSchema": {
            "type": "object",
            "required": ["sku"],
            "properties": {
                "sku": {"type": "string"},
                "delta_stock": {"type": "integer", "description": "Add or subtract units from current stock"},
                "stock": {"type": "integer", "description": "Set exact stock quantity"},
                "unit_price": {"type": "integer", "description": "Update unit price in INR"},
            },
        },
    },
    {
        "name": "delete_product",
        "description": "Permanently delete a SKU from inventory (Admin-only RBAC).",
        "required_permission": "inventory:delete",
        "inputSchema": {
            "type": "object",
            "required": ["sku"],
            "properties": {
                "sku": {"type": "string"},
            },
        },
    },
    {
        "name": "get_sales_summary",
        "description": "Retrieve Blackberrys D2C sales orders and revenue summary (optionally filtered by quarter).",
        "required_permission": "sales:read",
        "inputSchema": {
            "type": "object",
            "properties": {
                "quarter": {"type": "string", "description": "Optional quarter filter (Q3, Q4)"},
            },
        },
    },
    {
        "name": "record_sale",
        "description": "Record a new sales order and automatically decrement product stock.",
        "required_permission": "sales:create",
        "inputSchema": {
            "type": "object",
            "required": ["sku", "quantity"],
            "properties": {
                "sku": {"type": "string"},
                "quantity": {"type": "integer", "minimum": 1},
                "channel": {"type": "string", "default": "D2C Web"},
                "quarter": {"type": "string", "default": "Q4"},
            },
        },
    },
    {
        "name": "run_prompt_command",
        "description": "Execute a natural-language prompt against the Prompt-to-DB engine (with RBAC).",
        "required_permission": "prompt:read",
        "inputSchema": {
            "type": "object",
            "required": ["prompt"],
            "properties": {
                "prompt": {"type": "string", "description": "Natural language command, e.g. 'Show low stock < 15'"},
            },
        },
    },
    {
        "name": "export_inventory_report",
        "description": "Generate an inventory or sales export URL (CSV or XLSX).",
        "required_permission": "inventory:export",
        "inputSchema": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["csv", "xlsx"], "default": "csv"},
                "scope": {"type": "string", "enum": ["inventory", "sales"], "default": "inventory"},
                "quarter": {"type": "string"},
            },
        },
    },
]

TOOLS_BY_NAME = {t["name"]: t for t in TOOL_DEFINITIONS}


def _call_backend(
    method: str,
    path: str,
    headers: dict,
    params: Optional[dict] = None,
    json_body: Optional[dict] = None,
    backend_url: Optional[str] = None,
    local_client=None,
) -> tuple[int, Any]:
    base = (backend_url or os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:5000")).rstrip("/")
    if local_client is not None:
        resp = local_client.open(path, method=method, headers=headers, query_string=params, json=json_body)
        try:
            payload = resp.get_json()
        except Exception:
            payload = {"raw": resp.data.decode("utf-8", errors="replace")}
        return resp.status_code, payload

    with httpx.Client(timeout=15.0) as client:
        resp = client.request(method, f"{base}{path}", headers=headers, params=params, json=json_body)
        try:
            payload = resp.json()
        except Exception:
            payload = {"raw": resp.text}
        return resp.status_code, payload


def execute_mcp_tool(
    tool_name: str,
    arguments: dict,
    auth_headers: dict,
    backend_url: Optional[str] = None,
    local_client=None,
) -> tuple[int, Any]:
    args = arguments or {}

    if tool_name == "list_inventory":
        params = {k: v for k, v in args.items() if v is not None and v != ""}
        return _call_backend("GET", "/api/inventory", auth_headers, params=params, backend_url=backend_url, local_client=local_client)

    if tool_name == "get_product":
        sku = args.get("sku", "").strip()
        return _call_backend("GET", f"/api/inventory/{sku}", auth_headers, backend_url=backend_url, local_client=local_client)

    if tool_name == "create_product":
        return _call_backend("POST", "/api/inventory", auth_headers, json_body=args, backend_url=backend_url, local_client=local_client)

    if tool_name == "update_stock":
        sku = args.get("sku", "").strip()
        body = {k: v for k, v in args.items() if k != "sku" and v is not None}
        return _call_backend("PATCH", f"/api/inventory/{sku}", auth_headers, json_body=body, backend_url=backend_url, local_client=local_client)

    if tool_name == "delete_product":
        sku = args.get("sku", "").strip()
        return _call_backend("DELETE", f"/api/inventory/{sku}", auth_headers, backend_url=backend_url, local_client=local_client)

    if tool_name == "get_sales_summary":
        params = {"quarter": args["quarter"]} if args.get("quarter") else None
        return _call_backend("GET", "/api/sales", auth_headers, params=params, backend_url=backend_url, local_client=local_client)

    if tool_name == "record_sale":
        return _call_backend("POST", "/api/sales", auth_headers, json_body=args, backend_url=backend_url, local_client=local_client)

    if tool_name == "run_prompt_command":
        return _call_backend("POST", "/api/prompt/execute", auth_headers, json_body={"prompt": args.get("prompt", "")}, backend_url=backend_url, local_client=local_client)

    if tool_name == "export_inventory_report":
        fmt = args.get("format", "csv")
        scope = args.get("scope", "inventory")
        quarter = args.get("quarter", "")
        base = (backend_url or os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:5000")).rstrip("/")
        url = f"{base}/api/inventory/export?format={fmt}&scope={scope}" + (f"&quarter={quarter}" if quarter else "")
        return 200, {"export_url": url, "format": fmt, "scope": scope}

    return 404, {"error": "unknown_tool", "message": f"Tool '{tool_name}' is not registered."}
