"""Encrypt source connection details using the server's configured key."""

import json

from cryptography.fernet import Fernet, InvalidToken

from src.config import get_settings


def cipher() -> Fernet:
    key = get_settings().source_encryption_key
    if not key:
        raise ValueError("Thiếu SOURCE_ENCRYPTION_KEY trên backend.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError("SOURCE_ENCRYPTION_KEY không hợp lệ.") from exc


def encrypt_connection(connection: dict) -> str:
    return cipher().encrypt(json.dumps(connection).encode("utf-8")).decode("ascii")


def decrypt_connection(token: str) -> dict:
    try:
        return json.loads(cipher().decrypt(token.encode("ascii")))
    except (InvalidToken, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Không thể giải mã cấu hình nguồn.") from exc
