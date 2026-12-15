"""Tests for Phase 2: Prompt-to-DB CRUD, export triggers, and prompt-generated dashboards."""
from tests.conftest import login_human


def test_prompt_crud_lifecycle_and_rbac(client):
    admin_h = login_human(client, "admin@blackberrys.com", "Admin@123")
    analyst_h = login_human(client, "analyst@blackberrys.com", "Analyst@123")

    # Analyst can run read prompt
    r_read = client.post("/api/prompt/execute", headers=analyst_h, json={"prompt": "Show low stock < 15"})
    assert r_read.status_code == 200
    assert len(r_read.get_json()["items"]) == 3

    # Analyst blocked from write prompt
    r_blocked = client.post("/api/prompt/execute", headers=analyst_h, json={"prompt": "Restock BB-BLZ-042 by 40"})
    assert r_blocked.status_code == 403

    # Admin can restock, add SKU, and delete SKU via prompt
    r_restock = client.post("/api/prompt/execute", headers=admin_h, json={"prompt": "Restock BB-BLZ-042 by 40"})
    assert r_restock.status_code == 200
    assert r_restock.get_json()["item"]["stock"] == 94

    r_add = client.post("/api/prompt/execute", headers=admin_h, json={"prompt": "Add SKU BB-SHT-109"})
    assert r_add.status_code == 201
    assert r_add.get_json()["item"]["sku"] == "BB-SHT-109"

    r_del = client.post("/api/prompt/execute", headers=admin_h, json={"prompt": "Delete SKU BB-SHT-109"})
    assert r_del.status_code == 200

    # Export prompt
    r_exp = client.post("/api/prompt/execute", headers=analyst_h, json={"prompt": "Export Q4 CSV"})
    assert r_exp.status_code == 200
    assert "format=csv" in r_exp.get_json()["download_url"]
    assert "quarter=Q4" in r_exp.get_json()["download_url"]


def test_prompt_dashboard_generation(client):
    analyst_h = login_human(client, "analyst@blackberrys.com", "Analyst@123")
    resp = client.post(
        "/api/prompt/dashboard",
        headers=analyst_h,
        json={"prompt": "Show Q4 revenue by category and warehouse stock distribution"},
    )
    assert resp.status_code == 200
    dash = resp.get_json()["dashboard"]
    assert len(dash["kpis"]) == 4
    assert len(dash["charts"]) == 3
    assert dash["quarter_filter"] == "Q4"
