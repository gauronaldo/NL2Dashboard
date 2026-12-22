"""Database-backed rate limits for public account requests."""

import hashlib
import time

from src.services.workspace_db import PgDatabase


class AccountRateLimitError(Exception):
    def __init__(self, retry_at: float):
        self.retry_at = retry_at
        super().__init__("Account rate limit exceeded")


def check_account_rate(db, action: str, ip: str, email: str, *, now: float | None = None) -> None:
    """Check and record IP/account budgets in an already-open transaction."""
    current = time.time() if now is None else now
    if isinstance(db, PgDatabase):
        db.execute("SELECT pg_advisory_xact_lock(1492027)")
    is_email = action in {"request_verification", "request_password_reset"}
    window = 3600 if is_email else 900
    keys = [("ip", ip, 30 if is_email else 20), ("account", email.casefold().strip(), 3 if is_email else 10)]
    buckets = [(hashlib.sha256(f"{action}:{kind}:{value}".encode()).hexdigest(), maximum) for kind, value, maximum in keys]
    db.execute("DELETE FROM account_rate_events WHERE occurred_at<=?", (current - 3600,))
    for key, maximum in buckets:
        row = db.execute("SELECT MIN(occurred_at),COUNT(*) FROM account_rate_events WHERE bucket=? AND occurred_at>?",
                         (key, current - window)).fetchone()
        if row[1] >= maximum:
            raise AccountRateLimitError(row[0] + window)
    for key, _ in buckets:
        db.execute("INSERT INTO account_rate_events(bucket,occurred_at) VALUES(?,?)", (key, current))
