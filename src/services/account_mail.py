"""Send account action links through authenticated SMTP with STARTTLS."""

import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode, urlsplit

from src.config import get_settings
from src.services.account_tokens import TokenPurpose


def is_account_mail_configured() -> bool:
    settings = get_settings()
    base = urlsplit(settings.public_app_url)
    if (base.scheme != "https" or not base.hostname or base.username or base.password
            or base.path not in ("", "/") or base.query or base.fragment):
        return False
    return all((settings.smtp_host, settings.smtp_username, settings.smtp_password, settings.smtp_sender))


def send_account_link(recipient: str, purpose: TokenPurpose, token: str) -> None:
    settings = get_settings()
    base = urlsplit(settings.public_app_url)
    if (base.scheme != "https" or not base.hostname or base.username or base.password
            or base.path not in ("", "/") or base.query or base.fragment):
        raise ValueError("PUBLIC_APP_URL must be an HTTPS origin")
    if not all((settings.smtp_host, settings.smtp_username, settings.smtp_password, settings.smtp_sender)):
        raise ValueError("SMTP is not configured")
    page = "verify-email" if purpose == "verify_email" else "reset-password"
    link = settings.public_app_url.rstrip("/") + "/" + page + "#" + urlencode({"token": token})
    message = EmailMessage()
    message["From"] = settings.smtp_sender
    message["To"] = recipient
    message["Subject"] = "Xác minh email NL2Dashboard" if purpose == "verify_email" else "Đặt lại mật khẩu NL2Dashboard"
    message.set_content(f"Mở liên kết sau để tiếp tục:\n\n{link}\n\nNếu bạn không yêu cầu thao tác này, hãy bỏ qua email.")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
