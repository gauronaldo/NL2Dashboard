import os
import secrets

import psycopg
import pytest
from fastapi.testclient import TestClient

from src.api import workspace
from src.config import get_settings
from src.main import app


@pytest.mark.skipif(not os.getenv("TEST_ACCOUNT_POSTGRES"), reason="Set TEST_ACCOUNT_POSTGRES for disposable PostgreSQL account tests")
def test_account_verification_and_reset_on_postgres(monkeypatch):
    port = psycopg.conninfo.conninfo_to_dict(get_settings().warehouse_dsn).get("port", "55434")
    dsn = os.getenv("ACCOUNT_POSTGRES_DSN", f"postgresql://postgres:local_seed_admin@127.0.0.1:{port}/dashboard")
    settings = get_settings().model_copy(update={"app_env": "production", "database_url": dsn})
    monkeypatch.setattr(workspace, "DB", workspace.DEFAULT_DB)
    monkeypatch.setattr(workspace, "get_settings", lambda: settings)
    sent = []
    monkeypatch.setattr(workspace, "send_account_link", lambda *args: sent.append(args))
    email = f"test-{secrets.token_hex(8)}@example.test"
    credentials = {"email": email, "password": "password-1234"}
    client = TestClient(app)
    base = "/api/v1/workspace"
    assert client.post(base + "/auth/register", json=credentials).json() == {"email_verification_required": True}
    assert client.post(base + "/auth/login", json=credentials).status_code == 403
    assert client.post(base + "/account/verify", json={"token": sent[-1][2]}).status_code == 200
    assert client.post(base + "/auth/login", json=credentials).status_code == 200
    assert client.get(base + "/me").json()["email_verified"] is True
    assert client.post(base + "/account/request-password-reset", json={"email": email}).status_code == 200
    token = sent[-1][2]
    assert client.post(base + "/account/reset-password", json={"token": token, "password": "new-password-123"}).status_code == 200
    assert client.get(base + "/me").status_code == 401
    assert client.post(base + "/account/reset-password", json={"token": token, "password": "new-password-123"}).status_code == 400
    assert client.post(base + "/auth/login", json={"email": email, "password": "new-password-123"}).status_code == 200
