"""Prompt-to-DB CRUD, prompt export/upload triggers, and prompt-generated dashboard endpoints."""
from flask import Blueprint, g, jsonify, request

from backend.auth import require_auth
from backend.models import PromptLog
from backend.prompt_engine import build_dashboard_payload, execute_prompt

prompt_bp = Blueprint("prompt", __name__, url_prefix="/api/prompt")


@prompt_bp.post("/execute")
@require_auth("prompt:read")
def run_prompt():
    data = request.get_json(silent=True) or {}
    prompt_text = data.get("prompt") or ""
    payload, status_code = execute_prompt(prompt_text, g.current_actor)
    return jsonify(payload), status_code


@prompt_bp.post("/dashboard")
@require_auth("dashboard:generate")
def generate_prompt_dashboard():
    data = request.get_json(silent=True) or {}
    prompt_text = (data.get("prompt") or "Show Q4 revenue by category and warehouse stock distribution").strip()
    dashboard = build_dashboard_payload(prompt_text)
    return jsonify({"dashboard": dashboard})


@prompt_bp.get("/history")
@require_auth("prompt:read")
def get_prompt_history():
    limit = min(int(request.args.get("limit", 25)), 100)
    logs = PromptLog.query.order_by(PromptLog.id.desc()).limit(limit).all()
    return jsonify({"history": [item.to_dict() for item in logs]})
