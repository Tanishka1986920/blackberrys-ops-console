"""Flask application factory for Blackberrys Ops Console."""
from pathlib import Path
from flask import Flask, jsonify, send_from_directory

from backend.config import Config
from backend.models import db
from backend.routes.agent_routes import agent_bp
from backend.routes.auth_routes import auth_bp
from backend.routes.inventory_routes import inventory_bp
from backend.routes.prompt_routes import prompt_bp
from backend.routes.setup_routes import setup_bp
from backend.seed import seed_database

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(prompt_bp)
    app.register_blueprint(agent_bp)
    app.register_blueprint(setup_bp)

    @app.after_request
    def add_cors_headers(response):
        origin = app.config.get("FRONTEND_ORIGIN", "*")
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Headers"] = (
            "Content-Type, Authorization, X-Agent-API-Key, X-Agent-ID"
        )
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        return response

    @app.route("/api/<path:_any>", methods=["OPTIONS"])
    def cors_preflight(_any):
        return ("", 204)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "service": "blackberrys-ops-backend", "brand": Config.BRAND_NAME})

    @app.get("/")
    def serve_index():
        if FRONTEND_DIR.exists():
            return send_from_directory(FRONTEND_DIR, "index.html")
        return jsonify({"service": "Blackberrys Ops Console API", "docs": "/.well-known/agent-catalog.json"})

    @app.get("/<path:filename>")
    def serve_frontend_assets(filename: str):
        target = FRONTEND_DIR / filename
        if target.exists() and target.is_file():
            return send_from_directory(FRONTEND_DIR, filename)
        return jsonify({"error": "not_found", "path": filename}), 404

    with app.app_context():
        db.create_all()
        if not app.config.get("TESTING"):
            seed_database(reset=False)

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host=Config.BACKEND_HOST, port=Config.BACKEND_PORT, debug=False)
