"""Human authentication, role inspection, and audit log endpoints."""
from flask import Blueprint, g, jsonify, request

from backend.auth import authenticate_human, create_access_token, log_audit, require_auth
from backend.config import ROLE_PERMISSIONS
from backend.models import AgentClient, AuditLog, User

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/login")
def human_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"error": "missing_credentials", "message": "Email and password are required."}), 400

    user = authenticate_human(email, password)
    if not user:
        return jsonify({"error": "invalid_credentials", "message": "Invalid email or password."}), 401

    token = create_access_token(
        subject=user.email,
        actor_type="human",
        role=user.role,
        display_name=user.full_name,
    )
    g.current_actor = {"actor_id": user.email, "actor_type": "human", "role": user.role}
    log_audit("HUMAN_LOGIN", user.email, "SUCCESS", f"Logged in with role '{user.role}'.")

    return jsonify(
        {
            "access_token": token,
            "token_type": "Bearer",
            "user": user.to_dict(),
            "permissions": sorted(ROLE_PERMISSIONS.get(user.role, set())),
        }
    )


@auth_bp.get("/me")
@require_auth()
def current_me():
    actor = g.current_actor
    return jsonify(
        {
            "actor": actor,
            "permissions": sorted(ROLE_PERMISSIONS.get(actor["role"], set())),
        }
    )


@auth_bp.get("/users")
@require_auth("agent:manage")
def list_users_and_agents():
    users = [u.to_dict() for u in User.query.order_by(User.id.asc()).all()]
    agents = [a.to_dict() for a in AgentClient.query.order_by(AgentClient.id.asc()).all()]
    return jsonify({"users": users, "agents": agents, "role_matrix": {k: sorted(v) for k, v in ROLE_PERMISSIONS.items()}})


@auth_bp.get("/audit-logs")
@require_auth("audit:read")
def get_audit_logs():
    limit = min(int(request.args.get("limit", 50)), 200)
    logs = AuditLog.query.order_by(AuditLog.id.desc()).limit(limit).all()
    return jsonify({"logs": [entry.to_dict() for entry in logs]})
