import pytest
from fastapi.testclient import TestClient

from src.api import workspace
from src.config import get_settings
from src.main import app


def test_public_mode_rejects_other_sources_before_connecting(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "workspace.sqlite3")
    monkeypatch.setattr(workspace, "get_settings", lambda: get_settings().model_copy(update={"app_env": "production"}))
    monkeypatch.setattr(workspace, "limit_account_request", lambda *args: None)
    sent = []
    monkeypatch.setattr(workspace, "send_account_link", lambda *args: sent.append(args))
    client = TestClient(app)
    base = "/api/v1/workspace"
    credentials = {"email": "test@example.test", "password": "password-1234"}
    assert client.post(base + "/auth/register", json=credentials).json() == {"email_verification_required": True}
    assert client.post(base + "/auth/login", json=credentials).status_code == 403
    assert client.post(base + "/account/verify", json={"token": sent[0][2]}).status_code == 200
    assert client.post(base + "/auth/login", json=credentials).status_code == 200
    project = client.post(base + "/projects", json={"name": "public"}).json()["id"]
    sources = f"{base}/projects/{project}/sources"
    assert client.post(sources + "/sample").status_code == 403
    response = client.post(sources, json={"name": "external", "host": "127.0.0.1", "database": "x", "username": "x"})
    assert response.status_code == 403


def test_public_write_requires_allowed_origin(tmp_path, monkeypatch):
    import src.main as main

    monkeypatch.setattr(workspace, "DB", tmp_path / "workspace.sqlite3")
    monkeypatch.setattr(main, "settings", get_settings().model_copy(update={"app_env": "production", "cors_origins": "https://example.test"}))
    client = TestClient(app)
    path = "/api/v1/workspace/auth/register"
    credentials = {"email": "person@example.test", "password": "password-1234"}
    assert client.post(path, json=credentials).status_code == 403
    assert client.post(path, json=credentials, headers={"Origin": "https://evil.test"}).status_code == 403
    assert client.post(path, json=credentials, headers={"Origin": "https://example.test"}).status_code == 200
    assert client.get("/health").status_code == 200


def test_public_startup_fails_closed_until_account_and_quota_controls_exist(monkeypatch):
    import src.main as main

    monkeypatch.setattr(main, "get_settings", lambda: get_settings().model_copy(update={"app_env": "production"}))
    with pytest.raises(RuntimeError, match="Public deployment is disabled"):
        with TestClient(app):
            pass
