import sqlite3

import pytest

from src.services.llm_quota import QuotaExceededError, finish_llm_call, reserve_llm_call


@pytest.fixture
def db():
    with sqlite3.connect(":memory:") as connection:
        connection.executescript("""
            CREATE TABLE llm_usage(user_id TEXT NOT NULL,called_at REAL NOT NULL);
            CREATE TABLE llm_active(user_id TEXT PRIMARY KEY,reservation TEXT NOT NULL,expires_at REAL NOT NULL);
        """)
        yield connection


def test_active_reservation_and_per_minute_limit(db):
    now = 1_800_000_000.0
    token = reserve_llm_call(db, "user", now=now)
    with pytest.raises(QuotaExceededError):
        reserve_llm_call(db, "user", now=now + 1)
    finish_llm_call(db, "user", "wrong")
    with pytest.raises(QuotaExceededError):
        reserve_llm_call(db, "user", now=now + 1)
    finish_llm_call(db, "user", token)
    for offset in range(1, 5):
        token = reserve_llm_call(db, "user", now=now + offset)
        finish_llm_call(db, "user", token)
    with pytest.raises(QuotaExceededError) as rejected:
        reserve_llm_call(db, "user", now=now + 5)
    assert rejected.value.retry_at == now + 60
    assert reserve_llm_call(db, "user", now=now + 60)


def test_daily_user_and_global_limits(db):
    now = 1_800_000_000.0
    db.executemany("INSERT INTO llm_usage VALUES(?,?)", [("user", now - 300)] * 20)
    with pytest.raises(QuotaExceededError) as rejected:
        reserve_llm_call(db, "user", now=now)
    assert rejected.value.retry_at > now
    db.executemany("INSERT INTO llm_usage VALUES(?,?)", [("another", now - 300)] * 180)
    with pytest.raises(QuotaExceededError):
        reserve_llm_call(db, "third", now=now)
