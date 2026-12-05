"""Symmetric encryption at rest and token hashing for TIRZAH Connect."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

from cryptography.fernet import Fernet, InvalidToken

# Derived fallback key kept in process memory for local dev/tests when TIRZAH_CONNECT_KEY is unset.
_DEV_KEY = base64.urlsafe_b64encode(
    hashlib.sha256(b"tirzah-connect-local-dev-encryption-key-v1").digest()
)


def _fernet() -> Fernet:
    raw = os.environ.get("TIRZAH_CONNECT_KEY", "").strip()
    if raw:
        try:
            return Fernet(raw.encode("ascii"))
        except Exception:
            derived = base64.urlsafe_b64encode(hashlib.sha256(raw.encode("utf-8")).digest())
            return Fernet(derived)
    return Fernet(_DEV_KEY)


def encrypt_secret(plaintext: str) -> str:
    """Encrypt contact values or chat message bodies using Fernet (AES-CBC + HMAC)."""
    text = plaintext or ""
    if not text:
        return ""
    return _fernet().encrypt(text.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a stored Fernet ciphertext back to UTF-8 plaintext."""
    token = (ciphertext or "").strip()
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return ""


def hash_volunteer_token(token: str) -> str:
    """Salted-purpose SHA-256 digest for volunteer dashboard access tokens."""
    return hashlib.sha256(f"tirzah-vol-tok:{token}".encode("utf-8")).hexdigest()


def mint_volunteer_token() -> tuple[str, str]:
    """Return (raw_token, stored_hash)."""
    raw = f"vol_{secrets.token_urlsafe(24)}"
    return raw, hash_volunteer_token(raw)


def verify_token_hash(raw_token: str, stored_hash: str) -> bool:
    if not raw_token or not stored_hash:
        return False
    return hmac.compare_digest(hash_volunteer_token(raw_token), stored_hash)
