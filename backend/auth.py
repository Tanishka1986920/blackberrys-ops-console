"""Authentication and RBAC enforcement for Human Admins and AI Agents."""
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Optional
import bcrypt
import jwt
from flask import current_app, g, jsonify, request

from backend.config import ROLE_PERMISSIONS, has_permission
from backend.models import AgentClient, AuditLog, User, db


def verify_secret(raw_secret: str, hashed_secret: str) -> bool:
    try:
        return bcrypt.checkpw(raw_secret.encode("utf-8"), hashed_secret.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    subject: str,
    actor_type: str,
    role: str,
    display_name: str,
    expires_hours: int = 12,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "actor_type": actor_type,  # "human" | "agent"
        "role": role,
        "name": display_name,
        "permissions": sorted(ROLE_PERMISSIONS.get(role, set())),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=expires_hours)).timestamp()),
    }
    return jwt.encode(payload, current_app.config["JWT_SECRET_KEY"], algorithm="HS256")


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, current_app.config["JWT_SECRET_KEY"], algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def authenticate_agent_api_key(api_key: str, agent_id: Optional[str] = None) -> Optional[AgentClient]:
    """Verify an agent API key (optionally scoped to agent_id)."""
    query = AgentClient.query.filter_by(is_active=True)
    if agent_id:
        query = query.filter_by(agent_id=agent_id)
    for client in query.all():
        if verify_secret(api_key, client.api_key_hash):
            client.last_used_at = datetime.now(timezone.utc)
            db.session.commit()
            return client
    return None


def log_audit(action: str, target: str, status: str, details: str = "") -> None:
    actor = getattr(g, "current_actor", None) or {
        "actor_id": "anonymous",
        "actor_type": "unknown",
        "role": "none",
    }
    entry = AuditLog(
        actor_type=actor.get("actor_type", "unknown"),
        actor_id=actor.get("actor_id", "unknown"),
        role=actor.get("role", "none"),
        action=action,
        target=target,
        status=status,
        details=details,
    )
    db.session.add(entry)
    db.session.commit()


def _extract_actor_from_request() -> Optional[dict]:
    auth_header = request.headers.get("Authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        decoded = decode_token(token)
        if decoded:
            return {
                "actor_id": decoded["sub"],
                "actor_type": decoded.get("actor_type", "human"),
                "role": decoded.get("role", "analyst"),
                "name": decoded.get("name", decoded["sub"]),
                "auth_method": "jwt",
            }
        return None

    api_key = request.headers.get("X-Agent-API-Key", "").strip()
    agent_id = request.headers.get("X-Agent-ID", "").strip() or None
    if api_key:
        client = authenticate_agent_api_key(api_key, agent_id)
        if client:
            return {
                "actor_id": client.agent_id,
                "actor_type": "agent",
                "role": client.role,
                "name": client.name,
                "auth_method": "api_key",
            }
    return None


def require_auth(permission: Optional[str] = None, actor_types: Optional[tuple] = None):
    """Decorator enforcing authentication and optional RBAC permission."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            actor = _extract_actor_from_request()
            if not actor:
                return (
                    jsonify(
                        {
                            "error": "authentication_required",
                            "message": "Valid Bearer JWT or X-Agent-API-Key is required.",
                        }
                    ),
                    401,
                )

            if actor_types and actor["actor_type"] not in actor_types:
                return (
                    jsonify(
                        {
                            "error": "invalid_actor_type",
                            "message": f"Endpoint restricted to {', '.join(actor_types)} actors.",
                        }
                    ),
                    403,
                )

            g.current_actor = actor

            if permission and not has_permission(actor["role"], permission):
                log_audit(
                    action=f"RBAC_DENIED:{permission}",
                    target=request.path,
                    status="DENIED",
                    details=f"Role '{actor['role']}' lacks '{permission}' permission.",
                )
                return (
                    jsonify(
                        {
                            "error": "rbac_forbidden",
                            "message": f"Role '{actor['role']}' does not have '{permission}' permission.",
                            "required_permission": permission,
                            "actor_role": actor["role"],
                        }
                    ),
                    403,
                )

            return fn(*args, **kwargs)

        return wrapper

    return decorator


def authenticate_human(email: str, password: str) -> Optional[User]:
    user = User.query.filter_by(email=email.strip().lower(), is_active=True).first()
    if user and verify_secret(password, user.password_hash):
        return user
    return None
