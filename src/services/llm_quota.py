"""Persistent reservations for public LLM calls; caller owns the transaction."""

import secrets
import time
from datetime import UTC, datetime, timedelta
from datetime import time as day_time
from zoneinfo import ZoneInfo

from src.services.workspace_db import PgDatabase

ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
LEASE_SECONDS = 120


class QuotaExceededError(Exception):
    def __init__(self, retry_at: float):
        self.retry_at = retry_at
        super().__init__("LLM quota exceeded")


def reserve_llm_call(db, user_id: str, *, now: float | None = None) -> str:
    """Reserve one attempt atomically; call in a BEGIN IMMEDIATE transaction."""
    current = time.time() if now is None else now
    if isinstance(db, PgDatabase):
        db.execute("SELECT pg_advisory_xact_lock(1492026)")
    local = datetime.fromtimestamp(current, UTC).astimezone(ZONE)
    today = datetime.combine(local.date(), day_time.min, ZONE).timestamp()
    tomorrow = datetime.combine(local.date() + timedelta(days=1), day_time.min, ZONE).timestamp()
    db.execute("DELETE FROM llm_active WHERE expires_at<=?", (current,))
    active = db.execute("SELECT expires_at FROM llm_active WHERE user_id=?", (user_id,)).fetchone()
    if active:
        raise QuotaExceededError(active[0])
    recent = db.execute("SELECT MIN(called_at), COUNT(*) FROM llm_usage WHERE user_id=? AND called_at>?", (user_id, current - 60)).fetchone()
    if recent[1] >= 5:
        raise QuotaExceededError(recent[0] + 60)
    user_count = db.execute("SELECT COUNT(*) FROM llm_usage WHERE user_id=? AND called_at>=?", (user_id, today)).fetchone()[0]
    global_count = db.execute("SELECT COUNT(*) FROM llm_usage WHERE called_at>=?", (today,)).fetchone()[0]
    if user_count >= 20 or global_count >= 200:
        raise QuotaExceededError(tomorrow)
    reservation = secrets.token_hex(16)
    db.execute("INSERT INTO llm_usage(user_id,called_at) VALUES(?,?)", (user_id, current))
    db.execute("INSERT INTO llm_active(user_id,reservation,expires_at) VALUES(?,?,?)", (user_id, reservation, current + LEASE_SECONDS))
    return reservation


def finish_llm_call(db, user_id: str, reservation: str) -> None:
    db.execute("DELETE FROM llm_active WHERE user_id=? AND reservation=?", (user_id, reservation))
