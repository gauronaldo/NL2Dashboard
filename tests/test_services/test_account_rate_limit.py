import sqlite3

import pytest

from src.services.account_rate_limit import AccountRateLimitError, check_account_rate


def test_email_requests_are_limited_for_known_and_unknown_accounts():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE account_rate_events(bucket TEXT NOT NULL,occurred_at REAL NOT NULL)")
        for second in range(3):
            check_account_rate(db, "request_password_reset", "192.0.2.1", "Person@example.test", now=100 + second)
        with pytest.raises(AccountRateLimitError) as blocked:
            check_account_rate(db, "request_password_reset", "192.0.2.2", "person@example.test", now=103)
        assert blocked.value.retry_at == 3700
        assert check_account_rate(db, "request_password_reset", "192.0.2.2", "person@example.test", now=3700) is None
        assert all("person" not in row[0] and "192.0.2" not in row[0] for row in db.execute("SELECT bucket FROM account_rate_events"))


def test_login_and_email_budgets_are_separate():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE account_rate_events(bucket TEXT NOT NULL,occurred_at REAL NOT NULL)")
        for second in range(10):
            check_account_rate(db, "login", "192.0.2.1", "person@example.test", now=100 + second)
        with pytest.raises(AccountRateLimitError):
            check_account_rate(db, "login", "192.0.2.1", "person@example.test", now=110)
        check_account_rate(db, "request_verification", "192.0.2.1", "person@example.test", now=110)
