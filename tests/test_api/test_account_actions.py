from fastapi.testclient import TestClient

from src.api import workspace
from src.main import app
from src.services.account_tokens import issue_account_token


def test_account_actions_consume_tokens_and_revoke_sessions(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "account.sqlite3")
    client = TestClient(app)
    base = "/api/v1/workspace"
    email, password = "account@example.test", "old-password-123"
    user = client.post(base + "/auth/register", json={"email": email, "password": password}).json()
    with workspace.database() as db:
        verify = issue_account_token(db, user["id"], "verify_email")
        reset = issue_account_token(db, user["id"], "reset_password")
    assert client.post(base + "/account/verify", json={"token": verify}).status_code == 200
    assert client.post(base + "/account/verify", json={"token": verify}).status_code == 400
    assert client.post(base + "/account/reset-password", json={"token": reset, "password": "new-password-123"}).status_code == 200
    assert client.get(base + "/me").status_code == 401
    assert client.post(base + "/account/reset-password", json={"token": reset, "password": "new-password-123"}).status_code == 400
    assert client.post(base + "/auth/login", json={"email": email, "password": password}).status_code == 401
    assert client.post(base + "/auth/login", json={"email": email, "password": "new-password-123"}).status_code == 200


def test_reset_request_issues_a_link_without_disclosing_account_existence(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, "DB", tmp_path / "account.sqlite3")
    sent = []
    monkeypatch.setattr(workspace, "send_account_link", lambda *args: sent.append(args))
    client = TestClient(app)
    base = "/api/v1/workspace"
    client.post(base + "/auth/register", json={"email": "person@example.test", "password": "password-1234"})
    known = client.post(base + "/account/request-password-reset", json={"email": "PERSON@example.test"})
    unknown = client.post(base + "/account/request-password-reset", json={"email": "missing@example.test"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json() == {"ok": True}
    assert len(sent) == 1 and sent[0][:2] == ("person@example.test", "reset_password")
    assert client.post(base + "/account/reset-password", json={"token": sent[0][2], "password": "new-password-123"}).status_code == 200


def test_verification_resend_invalidates_previous_link_and_hides_delivery_errors(tmp_path, monkeypatch):
    from src.config import get_settings

    monkeypatch.setattr(workspace, "DB", tmp_path / "account.sqlite3")
    monkeypatch.setattr(workspace, "get_settings", lambda: get_settings().model_copy(update={"app_env": "production"}))
    monkeypatch.setattr(workspace, "limit_account_request", lambda *args: None)
    sent = []
    monkeypatch.setattr(workspace, "send_account_link", lambda *args: sent.append(args))
    client = TestClient(app)
    base = "/api/v1/workspace"
    credentials = {"email": "person@example.test", "password": "password-1234"}
    assert client.post(base + "/auth/register", json=credentials).json() == {"email_verification_required": True}
    assert client.post(base + "/account/request-verification", json={"email": credentials["email"]}).json() == {"ok": True}
    assert client.post(base + "/account/verify", json={"token": sent[0][2]}).status_code == 400
    assert client.post(base + "/account/verify", json={"token": sent[1][2]}).status_code == 200
    assert client.post(base + "/auth/login", json=credentials).status_code == 200
    assert client.get(base + "/me").json()["email_verified"] is True

    def fail_mail(*args):
        raise OSError("sensitive SMTP details")

    monkeypatch.setattr(workspace, "send_account_link", fail_mail)
    result = client.post(base + "/account/request-password-reset", json={"email": credentials["email"]})
    assert result.status_code == 200 and result.json() == {"ok": True}
    assert "sensitive" not in result.text
