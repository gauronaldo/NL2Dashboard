import pytest

from src.config import Settings
from src.services import account_mail


def test_mail_uses_tls_and_configured_https_origin(monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port, timeout))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def ehlo(self):
            calls.append(("ehlo",))

        def starttls(self, context):
            assert context.check_hostname
            calls.append(("tls",))

        def login(self, username, password):
            calls.append(("login", username, password))

        def send_message(self, message):
            calls.append(("message", message))

    settings = Settings(_env_file=None, public_app_url="https://demo.example", smtp_host="smtp.example",
                        smtp_sender="team@example.test", smtp_username="user", smtp_password="secret")
    monkeypatch.setattr(account_mail, "get_settings", lambda: settings)
    monkeypatch.setattr(account_mail.smtplib, "SMTP", FakeSMTP)
    account_mail.send_account_link("person@example.test", "verify_email", "token+value")
    assert [call[0] for call in calls] == ["connect", "ehlo", "tls", "ehlo", "login", "message"]
    message = calls[-1][1]
    assert message["To"] == "person@example.test"
    assert "https://demo.example/verify-email#token=token%2Bvalue" in message.get_content()


def test_mail_rejects_non_https_or_missing_configuration(monkeypatch):
    monkeypatch.setattr(account_mail, "get_settings", lambda: Settings(_env_file=None, public_app_url="http://example.test"))
    with pytest.raises(ValueError, match="HTTPS origin"):
        account_mail.send_account_link("person@example.test", "reset_password", "token")
