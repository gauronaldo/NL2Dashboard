"""One-use, expiring account verification and password-reset tokens.

The caller owns the transaction. Raw tokens are returned only to the caller and
must be delivered securely; they are never stored in the database.
"""

import hashlib
import secrets
import time
from typing import Literal

TokenPurpose = Literal["verify_email", "reset_password"]
TOKEN_LIFETIME = {"verify_email": 24 * 60 * 60, "reset_password": 15 * 60}


def issue_account_token(db, user_id: str, purpose: TokenPurpose, *, now: float | None = None) -> str:
    issued = time.time() if now is None else now
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    db.execute("DELETE FROM account_action_tokens WHERE user_id=? AND purpose=?", (user_id, purpose))
    db.execute("INSERT INTO account_action_tokens(token_hash,user_id,purpose,expires_at) VALUES(?,?,?,?)",
               (digest, user_id, purpose, issued + TOKEN_LIFETIME[purpose]))
    return token


def consume_account_token(db, token: str, purpose: TokenPurpose, *, now: float | None = None) -> str | None:
    current = time.time() if now is None else now
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    row = db.execute("DELETE FROM account_action_tokens WHERE token_hash=? AND purpose=? AND expires_at>? RETURNING user_id",
                     (digest, purpose, current)).fetchone()
    return row[0] if row else None


def verify_email(db, token: str, *, now: float | None = None) -> bool:
    current = time.time() if now is None else now
    user_id = consume_account_token(db, token, "verify_email", now=current)
    if user_id is None:
        return False
    db.execute("INSERT INTO account_verifications(user_id,verified_at) VALUES(?,?) ON CONFLICT(user_id) DO NOTHING",
               (user_id, current))
    return True


def reset_password(db, token: str, password: str, *, now: float | None = None) -> bool:
    user_id = consume_account_token(db, token, "reset_password", now=now)
    if user_id is None:
        return False
    salt = secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
    db.execute("UPDATE users SET password=? WHERE id=?", (salt + ":" + digest, user_id))
    db.execute("DELETE FROM tokens WHERE user_id=?", (user_id,))
    db.execute("DELETE FROM account_action_tokens WHERE user_id=? AND purpose=?", (user_id, "reset_password"))
    return True
