import hashlib
import sqlite3

from src.services.account_tokens import consume_account_token, issue_account_token, reset_password, verify_email


def test_tokens_are_hashed_single_use_and_purpose_scoped():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE account_action_tokens(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,purpose TEXT NOT NULL,expires_at REAL NOT NULL)")
        token = issue_account_token(db, "user-1", "verify_email", now=100)
        stored = db.execute("SELECT token_hash FROM account_action_tokens").fetchone()[0]
        assert stored == hashlib.sha256(token.encode()).hexdigest() and stored != token
        assert consume_account_token(db, token, "reset_password", now=101) is None
        assert consume_account_token(db, token, "verify_email", now=101) == "user-1"
        assert consume_account_token(db, token, "verify_email", now=102) is None


def test_expiry_and_reissue_invalidate_old_token():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE account_action_tokens(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,purpose TEXT NOT NULL,expires_at REAL NOT NULL)")
        old = issue_account_token(db, "user-1", "reset_password", now=100)
        new = issue_account_token(db, "user-1", "reset_password", now=101)
        assert consume_account_token(db, old, "reset_password", now=102) is None
        assert consume_account_token(db, new, "reset_password", now=1001) is None


def test_verification_and_reset_update_account_and_revoke_sessions():
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE account_action_tokens(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL,purpose TEXT NOT NULL,expires_at REAL NOT NULL);
            CREATE TABLE account_verifications(user_id TEXT PRIMARY KEY,verified_at REAL NOT NULL);
            CREATE TABLE users(id TEXT PRIMARY KEY,password TEXT NOT NULL);
            CREATE TABLE tokens(token TEXT PRIMARY KEY,user_id TEXT NOT NULL);
            INSERT INTO users VALUES('user-1','old');
            INSERT INTO tokens VALUES('session-1','user-1');
            INSERT INTO tokens VALUES('session-2','user-2');
        """)
        verification = issue_account_token(db, "user-1", "verify_email", now=100)
        reset = issue_account_token(db, "user-1", "reset_password", now=100)
        assert verify_email(db, verification, now=101)
        assert not verify_email(db, verification, now=102)
        assert db.execute("SELECT verified_at FROM account_verifications WHERE user_id=?", ("user-1",)).fetchone()[0] == 101
        assert reset_password(db, reset, "a-new-password", now=102)
        assert not reset_password(db, reset, "another-password", now=103)
        salt, digest = db.execute("SELECT password FROM users WHERE id='user-1'").fetchone()[0].split(":")
        assert digest == hashlib.scrypt(b"a-new-password", salt=salt.encode(), n=16384, r=8, p=1).hex()
        assert db.execute("SELECT user_id FROM tokens").fetchall() == [("user-2",)]
