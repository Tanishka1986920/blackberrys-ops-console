"""Tests for Phase 3 & 4: Agent Login, Agentic JSON Serving, MCP Server RBAC, and Setup Workflow."""
from tests.conftest import login_agent, login_human


def test_agent_discovery_and_auth_rbac(client):
    # Public discovery manifest
    manifest = client.get("/.well-known/agent-catalog.json")
    assert manifest.status_code == 200
    assert manifest.get_json()["brand"] == "Blackberrys"

    # Unauthenticated agent catalog request fails
    unauth = client.get("/api/agent/v1/catalog")
    assert unauth.status_code == 401

    # Reader agent logs in via /api/agent/auth/login
    reader_h = login_agent(client, "agent-bi-reader", "bb_agent_reader_key_2026")
    cat = client.get("/api/agent/v1/catalog", headers=reader_h)
    assert cat.status_code == 200
    assert cat.get_json()["summary"]["sku_count"] == 6

    # Reader agent blocked from updating stock
    denied = client.patch("/api/agent/v1/inventory/BB-BLZ-042", headers=reader_h, json={"delta_stock": 10})
    assert denied.status_code == 403

    # Operator agent can restock, but cannot delete
    op_h = login_agent(client, "agent-restock-bot", "bb_agent_operator_key_2026")
    ok_patch = client.patch("/api/agent/v1/inventory/BB-BLZ-042", headers=op_h, json={"delta_stock": 5})
    assert ok_patch.status_code == 200
    assert ok_patch.get_json()["item"]["stock"] == 59

    op_del = client.delete("/api/agent/v1/inventory/BB-BLZ-042", headers=op_h)
    assert op_del.status_code == 403


def test_mcp_jsonrpc_tools_and_rbac(client):
    # Initialize & tools/list
    init_resp = client.post("/api/setup/mcp-rpc", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp.status_code == 200
    assert init_resp.get_json()["result"]["serverInfo"]["name"] == "blackberrys-ops-mcp"

    list_resp = client.post("/api/setup/mcp-rpc", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert list_resp.status_code == 200
    tool_names = [t["name"] for t in list_resp.get_json()["result"]["tools"]]
    assert "list_inventory" in tool_names
    assert "delete_product" in tool_names

    # Unauthenticated tools/call -> 401 (-32001)
    unauth_call = client.post(
        "/api/setup/mcp-rpc",
        json={"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_inventory", "arguments": {}}},
    )
    assert unauth_call.status_code == 401
    assert unauth_call.get_json()["error"]["code"] == -32001

    # Reader agent allowed to list_inventory
    reader_call = client.post(
        "/api/setup/mcp-rpc",
        headers={"X-Agent-API-Key": "bb_agent_reader_key_2026"},
        json={"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "list_inventory", "arguments": {"low_stock_lt": 15}}},
    )
    assert reader_call.status_code == 200
    assert reader_call.get_json()["result"]["structuredContent"]["filtered_count"] == 3

    # Reader agent blocked from update_stock -> 403 (-32003)
    blocked_call = client.post(
        "/api/setup/mcp-rpc",
        headers={"X-Agent-API-Key": "bb_agent_reader_key_2026"},
        json={"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "update_stock", "arguments": {"sku": "BB-BLZ-042", "delta_stock": 10}}},
    )
    assert blocked_call.status_code == 403
    assert blocked_call.get_json()["error"]["code"] == -32003

    # Admin agent allowed to update_stock
    admin_call = client.post(
        "/api/setup/mcp-rpc",
        headers={"X-Agent-API-Key": "bb_agent_admin_key_2026"},
        json={"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "update_stock", "arguments": {"sku": "BB-BLZ-042", "delta_stock": 6}}},
    )
    assert admin_call.status_code == 200
    assert admin_call.get_json()["result"]["structuredContent"]["item"]["stock"] == 60


def test_phase4_setup_workflow(client):
    admin_h = login_human(client, "admin@blackberrys.com", "Admin@123")
    resp = client.post(
        "/api/setup/generate",
        headers=admin_h,
        json={"brand_name": "Blackberrys", "brand_url": "https://blackberrys.com"},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["base_ecommerce_site"]["database_summary"]["sku_count"] == 6
    assert "catalog" in data["agentic_json_site"]["json_endpoints"]
