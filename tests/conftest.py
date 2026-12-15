"""Pytest fixtures for isolated Flask backend and MCP testing."""
from pathlib import Path
import sys
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import create_app
from backend.models import db
from backend.seed import seed_database


@pytest.fixture()
def app(tmp_path):
    db_file = tmp_path / "test_blackberrys.db"
    application = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_file.as_posix()}",
        }
    )
    with application.app_context():
        db.create_all()
        seed_database(reset=True)
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


def login_human(client, email: str, password: str) -> dict:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.get_json()
    token = resp.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def login_agent(client, agent_id: str, api_key: str) -> dict:
    resp = client.post("/api/agent/auth/login", json={"agent_id": agent_id, "api_key": api_key})
    assert resp.status_code == 200, resp.get_json()
    token = resp.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
