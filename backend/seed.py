"""Database seeder for Blackberrys D2C catalog, sales history, human RBAC users, and AI agents."""
from datetime import datetime, timedelta, timezone
import bcrypt

from backend.models import db, User, AgentClient, Product, SaleRecord, AuditLog

# Demo credentials documented in README.md and docs/auth-rbac.md for evaluation
DEMO_HUMAN_USERS = [
    {
        "email": "admin@blackberrys.com",
        "full_name": "Aarav Mehta (Admin)",
        "password": "Admin@123",
        "role": "admin",
    },
    {
        "email": "manager@blackberrys.com",
        "full_name": "Riya Kapoor (Inventory Manager)",
        "password": "Manager@123",
        "role": "inventory_manager",
    },
    {
        "email": "analyst@blackberrys.com",
        "full_name": "Kabir Sharma (Analyst)",
        "password": "Analyst@123",
        "role": "analyst",
    },
]

DEMO_AGENT_CLIENTS = [
    {
        "agent_id": "agent-ops-admin",
        "name": "Blackberrys Ops Copilot (Admin Agent)",
        "api_key": "bb_agent_admin_key_2026",
        "role": "agent_admin",
        "description": "Full CRUD + MCP execution agent for autonomous inventory replenishment and SKU lifecycle.",
    },
    {
        "agent_id": "agent-restock-bot",
        "name": "Warehouse Restock Bot (Operator Agent)",
        "api_key": "bb_agent_operator_key_2026",
        "role": "agent_operator",
        "description": "Can read catalog, create/update stock, and record sales. Blocked from deleting SKUs.",
    },
    {
        "agent_id": "agent-bi-reader",
        "name": "Catalog Intelligence Agent (Reader Agent)",
        "api_key": "bb_agent_reader_key_2026",
        "role": "agent_reader",
        "description": "Read-only agentic JSON and MCP analytics access. Blocked from all write/delete actions.",
    },
]

INITIAL_PRODUCTS = [
    {
        "sku": "BB-BLZ-042",
        "name": "Slim Fit Wool Blazer — Navy",
        "category": "Blazers",
        "warehouse": "Gurugram Hub",
        "unit_price": 12990,
        "stock": 54,
        "reorder_threshold": 15,
        "shopify_product_id": "shpfy_90421001",
    },
    {
        "sku": "BB-CHN-118",
        "name": "Urban Stretch Chinos — Khaki",
        "category": "Chinos",
        "warehouse": "Mumbai West",
        "unit_price": 3490,
        "stock": 9,
        "reorder_threshold": 15,
        "shopify_product_id": "shpfy_90421002",
    },
    {
        "sku": "BB-SHT-205",
        "name": "Egyptian Cotton Shirt — White",
        "category": "Shirts",
        "warehouse": "Bengaluru DC",
        "unit_price": 2990,
        "stock": 142,
        "reorder_threshold": 15,
        "shopify_product_id": "shpfy_90421003",
    },
    {
        "sku": "BB-SUT-019",
        "name": "TechPro 2-Piece Suit — Charcoal",
        "category": "Suits",
        "warehouse": "Gurugram Hub",
        "unit_price": 19990,
        "stock": 0,
        "reorder_threshold": 15,
        "shopify_product_id": "shpfy_90421004",
    },
    {
        "sku": "BB-BLZ-087",
        "name": "Linen Nehru Jacket — Olive",
        "category": "Blazers",
        "warehouse": "Delhi South",
        "unit_price": 7990,
        "stock": 11,
        "reorder_threshold": 15,
        "shopify_product_id": "shpfy_90421005",
    },
    {
        "sku": "BB-CHN-304",
        "name": "Tailored Pleated Trousers — Slate",
        "category": "Chinos",
        "warehouse": "Mumbai West",
        "unit_price": 3990,
        "stock": 38,
        "reorder_threshold": 15,
        "shopify_product_id": "shpfy_90421006",
    },
]

INITIAL_SALES = [
    ("ORD-BB-4001", "BB-BLZ-042", 18, 12990, "D2C Web", "Gurugram Hub", "Q4", 2),
    ("ORD-BB-4002", "BB-SHT-205", 64, 2990, "D2C Web", "Bengaluru DC", "Q4", 3),
    ("ORD-BB-4003", "BB-SUT-019", 14, 19990, "Flagship Omni", "Gurugram Hub", "Q4", 5),
    ("ORD-BB-4004", "BB-CHN-118", 35, 3490, "Marketplace", "Mumbai West", "Q4", 7),
    ("ORD-BB-4005", "BB-BLZ-087", 22, 7990, "D2C App", "Delhi South", "Q4", 9),
    ("ORD-BB-4006", "BB-CHN-304", 29, 3990, "D2C Web", "Mumbai West", "Q4", 12),
    ("ORD-BB-4007", "BB-BLZ-042", 12, 12990, "Flagship Omni", "Gurugram Hub", "Q3", 38),
    ("ORD-BB-4008", "BB-SHT-205", 50, 2990, "D2C App", "Bengaluru DC", "Q3", 45),
    ("ORD-BB-4009", "BB-SUT-019", 9, 19990, "D2C Web", "Gurugram Hub", "Q3", 52),
    ("ORD-BB-4010", "BB-CHN-118", 27, 3490, "D2C Web", "Mumbai West", "Q3", 60),
    ("ORD-BB-4011", "BB-BLZ-087", 15, 7990, "Marketplace", "Delhi South", "Q3", 66),
    ("ORD-BB-4012", "BB-CHN-304", 19, 3990, "D2C App", "Mumbai West", "Q3", 72),
]


def _hash_secret(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def seed_database(reset: bool = False) -> dict:
    """Idempotently seed demo users, agent clients, Blackberrys SKUs, and sales records."""
    if reset:
        SaleRecord.query.delete()
        Product.query.delete()
        User.query.delete()
        AgentClient.query.delete()
        AuditLog.query.delete()
        db.session.commit()

    created = {"users": 0, "agents": 0, "products": 0, "sales": 0}

    for u in DEMO_HUMAN_USERS:
        if not User.query.filter_by(email=u["email"]).first():
            db.session.add(
                User(
                    email=u["email"],
                    full_name=u["full_name"],
                    password_hash=_hash_secret(u["password"]),
                    role=u["role"],
                )
            )
            created["users"] += 1

    for a in DEMO_AGENT_CLIENTS:
        if not AgentClient.query.filter_by(agent_id=a["agent_id"]).first():
            db.session.add(
                AgentClient(
                    agent_id=a["agent_id"],
                    name=a["name"],
                    api_key_hash=_hash_secret(a["api_key"]),
                    api_key_prefix=a["api_key"][:12] + "...",
                    role=a["role"],
                    description=a["description"],
                )
            )
            created["agents"] += 1

    for p in INITIAL_PRODUCTS:
        if not Product.query.filter_by(sku=p["sku"]).first():
            db.session.add(Product(**p, brand="Blackberrys"))
            created["products"] += 1

    db.session.flush()

    now = datetime.now(timezone.utc)
    for order_ref, sku, qty, unit_price, channel, warehouse, quarter, days_ago in INITIAL_SALES:
        if not SaleRecord.query.filter_by(order_ref=order_ref).first():
            db.session.add(
                SaleRecord(
                    order_ref=order_ref,
                    sku=sku,
                    quantity=qty,
                    unit_price=unit_price,
                    total_amount=qty * unit_price,
                    channel=channel,
                    warehouse=warehouse,
                    quarter=quarter,
                    sold_at=now - timedelta(days=days_ago),
                )
            )
            created["sales"] += 1

    if created["products"] > 0:
        db.session.add(
            AuditLog(
                actor_type="system",
                actor_id="seed.py",
                role="admin",
                action="SEED_CATALOG",
                target="Blackberrys D2C",
                status="SUCCESS",
                details=f"Seeded {created['products']} SKUs and {created['sales']} sales records.",
            )
        )

    db.session.commit()
    return created


if __name__ == "__main__":
    from backend.app import create_app

    app = create_app()
    with app.app_context():
        result = seed_database(reset=False)
        print("Database seeded:", result)
