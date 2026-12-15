"""Authentication and RBAC middleware for the Blackberrys MCP Server."""
import os
from typing import Optional
import httpx

from backend.config import ROLE_PERMISSIONS, has_permission


class MCPAuthError(Exception):
    def __init__(self, code: int, message: str, status_code: int = 401):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def authenticate_mcp_actor(
    headers: Optional[dict] = None,
    backend_url: Optional[str] = None,
    local_client=None,
) -> dict:
    """
    Authenticate an MCP caller via Bearer JWT or X-Agent-API-Key.
    Falls back to MCP_AGENT_API_KEY / MCP_AGENT_TOKEN env vars for stdio transport.
    """
    hdrs = {k.lower(): v for k, v in (headers or {}).items()}
    auth_header = hdrs.get("authorization", "").strip()
    api_key = hdrs.get("x-agent-api-key", "").strip() or os.getenv("MCP_AGENT_API_KEY", "").strip()
    agent_id = hdrs.get("x-agent-id", "").strip() or os.getenv("MCP_AGENT_ID", "").strip()

    if not auth_header and os.getenv("MCP_AGENT_TOKEN"):
        auth_header = f"Bearer {os.getenv('MCP_AGENT_TOKEN').strip()}"

    req_headers = {}
    if auth_header:
        req_headers["Authorization"] = auth_header
    elif api_key:
        req_headers["X-Agent-API-Key"] = api_key
        if agent_id:
            req_headers["X-Agent-ID"] = agent_id
    else:
        raise MCPAuthError(
            -32001,
            "MCP authentication required: provide 'Authorization: Bearer <jwt>' or 'X-Agent-API-Key'.",
            401,
        )

    base = (backend_url or os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:5000")).rstrip("/")

    if local_client is not None:
        resp = local_client.get("/api/auth/me", headers=req_headers)
        if resp.status_code != 200:
            raise MCPAuthError(-32001, "Invalid MCP agent credentials or expired token.", 401)
        data = resp.get_json()
        return {"actor": data["actor"], "headers": req_headers}

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(f"{base}/api/auth/me", headers=req_headers)
    except Exception as exc:
        raise MCPAuthError(-32002, f"Unable to reach auth backend at {base}: {exc}", 502)

    if resp.status_code != 200:
        raise MCPAuthError(-32001, "Invalid MCP agent credentials or expired token.", 401)

    data = resp.json()
    return {"actor": data["actor"], "headers": req_headers}


def enforce_tool_rbac(actor: dict, required_permission: str) -> None:
    """Verify the authenticated MCP actor holds the tool's required RBAC permission."""
    role = actor.get("role", "")
    if not has_permission(role, required_permission):
        allowed = sorted(ROLE_PERMISSIONS.get(role, set()))
        raise MCPAuthError(
            -32003,
            f"RBAC Forbidden: role '{role}' lacks '{required_permission}'. Allowed permissions: {allowed}",
            403,
        )
