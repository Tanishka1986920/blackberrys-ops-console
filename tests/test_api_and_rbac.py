"""Tests for Phase 1: Base Admin API, Human RBAC, and Excel (.xlsx/.csv) import/export."""
import io
from backend.excel_utils import INVENTORY_COLUMNS, build_xlsx_bytes, parse_xlsx_bytes
from tests.conftest import login_human


def test_unauthenticated_blocked(client):
    resp = client.get("/api/inventory")
    assert resp.status_code == 401


def test_seeded_inventory_and_kpis(client):
    headers = login_human(client, "admin@blackberrys.com", "Admin@123")
    resp = client.get("/api/inventory", headers=headers)
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["kpis"]["active_skus"] == 6
    assert data["kpis"]["low_and_out_of_stock"] == 3


def test_human_rbac_matrix(client):
    admin_h = login_human(client, "admin@blackberrys.com", "Admin@123")
    mgr_h = login_human(client, "manager@blackberrys.com", "Manager@123")
    analyst_h = login_human(client, "analyst@blackberrys.com", "Analyst@123")

    # Analyst cannot create or update or delete
    r1 = client.post(
        "/api/inventory",
        headers=analyst_h,
        json={"sku": "BB-TST-001", "name": "Test Item", "unit_price": 1990, "stock": 10},
    )
    assert r1.status_code == 403

    r2 = client.patch("/api/inventory/BB-BLZ-042", headers=analyst_h, json={"delta_stock": 5})
    assert r2.status_code == 403

    # Inventory Manager can create & update, but CANNOT delete
    r3 = client.post(
        "/api/inventory",
        headers=mgr_h,
        json={"sku": "BB-TST-002", "name": "Manager Created Shirt", "unit_price": 2490, "stock": 20},
    )
    assert r3.status_code == 201

    r4 = client.delete("/api/inventory/BB-TST-002", headers=mgr_h)
    assert r4.status_code == 403

    # Admin CAN delete
    r5 = client.delete("/api/inventory/BB-TST-002", headers=admin_h)
    assert r5.status_code == 200


def test_xlsx_upload_and_export_roundtrip(client):
    admin_h = login_human(client, "admin@blackberrys.com", "Admin@123")
    rows = [
        {
            "sku": "BB-XLS-901",
            "name": "Excel Imported Silk Tie",
            "category": "Accessories",
            "warehouse": "Delhi South",
            "unit_price": 1490,
            "stock": 35,
            "reorder_threshold": 15,
        }
    ]
    xlsx_data = build_xlsx_bytes(rows, INVENTORY_COLUMNS)
    resp = client.post(
        "/api/inventory/upload",
        headers=admin_h,
        data={"file": (io.BytesIO(xlsx_data), "test_catalog.xlsx")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 200
    assert resp.get_json()["created"] == 1

    export_resp = client.get("/api/inventory/export?format=xlsx&scope=inventory", headers=admin_h)
    assert export_resp.status_code == 200
    parsed = parse_xlsx_bytes(export_resp.data)
    skus = [r["sku"] for r in parsed]
    assert "BB-XLS-901" in skus
    assert "BB-BLZ-042" in skus
