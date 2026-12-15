"""Application configuration and RBAC permission definitions."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-blackberrys-jwt-secret-change-in-prod")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-blackberrys-jwt-secret-change-in-prod")
    MCP_AUTH_SECRET = os.getenv("MCP_AUTH_SECRET", "dev-blackberrys-mcp-secret-change-in-prod")

    DEFAULT_DB_PATH = BASE_DIR / "backend" / "blackberrys_ops.db"
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    BACKEND_HOST = os.getenv("BACKEND_HOST", "0.0.0.0")
    BACKEND_PORT = int(os.getenv("BACKEND_PORT", "5000"))
    FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "*")

    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "none")
    LLM_API_KEY = os.getenv("LLM_API_KEY", "")
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

    SHOPIFY_STORE_URL = os.getenv("SHOPIFY_STORE_URL", "")
    SHOPIFY_ADMIN_TOKEN = os.getenv("SHOPIFY_ADMIN_TOKEN", "")

    LOW_STOCK_THRESHOLD = 15
    BRAND_NAME = "Blackberrys"
    BRAND_URL = "https://blackberrys.com"


# Canonical RBAC Permission Matrix for both Human Users and AI Agents
ROLE_PERMISSIONS = {
    # Human roles
    "admin": {
        "inventory:read",
        "inventory:create",
        "inventory:update",
        "inventory:delete",
        "inventory:upload",
        "inventory:export",
        "sales:read",
        "sales:create",
        "prompt:read",
        "prompt:write",
        "prompt:delete",
        "dashboard:generate",
        "agent:manage",
        "setup:run",
        "audit:read",
    },
    "inventory_manager": {
        "inventory:read",
        "inventory:create",
        "inventory:update",
        "inventory:upload",
        "inventory:export",
        "sales:read",
        "sales:create",
        "prompt:read",
        "prompt:write",
        "dashboard:generate",
        "audit:read",
    },
    "analyst": {
        "inventory:read",
        "inventory:export",
        "sales:read",
        "prompt:read",
        "dashboard:generate",
    },
    # AI Agent roles
    "agent_admin": {
        "inventory:read",
        "inventory:create",
        "inventory:update",
        "inventory:delete",
        "inventory:export",
        "sales:read",
        "sales:create",
        "prompt:read",
        "prompt:write",
        "prompt:delete",
        "dashboard:generate",
        "mcp:execute",
    },
    "agent_operator": {
        "inventory:read",
        "inventory:create",
        "inventory:update",
        "inventory:export",
        "sales:read",
        "sales:create",
        "prompt:read",
        "prompt:write",
        "dashboard:generate",
        "mcp:execute",
    },
    "agent_reader": {
        "inventory:read",
        "inventory:export",
        "sales:read",
        "prompt:read",
        "dashboard:generate",
        "mcp:execute",
    },
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())
