"""SQLAlchemy ORM models for Blackberrys Ops Console."""
from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(40), nullable=False, default="analyst")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "full_name": self.full_name,
            "role": self.role,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AgentClient(db.Model):
    __tablename__ = "agent_clients"

    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.String(80), unique=True, nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    api_key_hash = db.Column(db.String(255), nullable=False)
    api_key_prefix = db.Column(db.String(24), nullable=False)
    role = db.Column(db.String(40), nullable=False, default="agent_reader")
    description = db.Column(db.Text, default="")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_used_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "agent_id": self.agent_id,
            "name": self.name,
            "api_key_prefix": self.api_key_prefix,
            "role": self.role,
            "description": self.description,
            "is_active": self.is_active,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(40), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(80), nullable=False, index=True)
    warehouse = db.Column(db.String(100), nullable=False, index=True)
    unit_price = db.Column(db.Integer, nullable=False)
    stock = db.Column(db.Integer, nullable=False, default=0)
    reorder_threshold = db.Column(db.Integer, nullable=False, default=15)
    brand = db.Column(db.String(80), nullable=False, default="Blackberrys")
    shopify_product_id = db.Column(db.String(64), nullable=True)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
    created_at = db.Column(db.DateTime, default=utcnow)

    sales = db.relationship("SaleRecord", backref="product", cascade="all, delete-orphan", lazy=True)

    @property
    def stock_status(self) -> str:
        if self.stock <= 0:
            return "Out of Stock"
        if self.stock < self.reorder_threshold:
            return "Low Stock"
        return "In Stock"

    @property
    def stock_value(self) -> int:
        return int(self.unit_price) * int(self.stock)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "sku": self.sku,
            "name": self.name,
            "category": self.category,
            "warehouse": self.warehouse,
            "unit_price": self.unit_price,
            "currency": "INR",
            "stock": self.stock,
            "reorder_threshold": self.reorder_threshold,
            "status": self.stock_status,
            "stock_value": self.stock_value,
            "brand": self.brand,
            "shopify_product_id": self.shopify_product_id,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class SaleRecord(db.Model):
    __tablename__ = "sales_records"

    id = db.Column(db.Integer, primary_key=True)
    order_ref = db.Column(db.String(60), unique=True, nullable=False, index=True)
    sku = db.Column(db.String(40), db.ForeignKey("products.sku", ondelete="CASCADE"), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Integer, nullable=False)
    total_amount = db.Column(db.Integer, nullable=False)
    channel = db.Column(db.String(60), nullable=False, default="D2C Web")
    warehouse = db.Column(db.String(100), nullable=False)
    quarter = db.Column(db.String(16), nullable=False, default="Q4")
    sold_at = db.Column(db.DateTime, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "order_ref": self.order_ref,
            "sku": self.sku,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "total_amount": self.total_amount,
            "currency": "INR",
            "channel": self.channel,
            "warehouse": self.warehouse,
            "quarter": self.quarter,
            "sold_at": self.sold_at.isoformat() if self.sold_at else None,
        }


class PromptLog(db.Model):
    __tablename__ = "prompt_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_type = db.Column(db.String(20), nullable=False)
    actor_id = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(40), nullable=False)
    prompt_text = db.Column(db.Text, nullable=False)
    intent = db.Column(db.String(60), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    response_summary = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "actor_type": self.actor_type,
            "actor_id": self.actor_id,
            "role": self.role,
            "prompt_text": self.prompt_text,
            "intent": self.intent,
            "status": self.status,
            "response_summary": self.response_summary,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    actor_type = db.Column(db.String(20), nullable=False)
    actor_id = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(40), nullable=False)
    action = db.Column(db.String(80), nullable=False)
    target = db.Column(db.String(120), nullable=False)
    status = db.Column(db.String(30), nullable=False)
    details = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "actor_type": self.actor_type,
            "actor_id": self.actor_id,
            "role": self.role,
            "action": self.action,
            "target": self.target,
            "status": self.status,
            "details": self.details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
