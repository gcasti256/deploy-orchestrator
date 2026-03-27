"""Encryption helpers — Fernet-based symmetric encryption with PBKDF2 key derivation."""

from __future__ import annotations

import base64
import os

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


def derive_key(password: str, salt: bytes | None = None) -> tuple[bytes, bytes]:
    """Derive a Fernet-compatible encryption key from a password using PBKDF2.

    Args:
        password: The master password to derive from.
        salt: Optional salt bytes.  If ``None``, 16 random bytes are generated.

    Returns:
        A ``(key, salt)`` tuple.  The *key* is a URL-safe base64-encoded
        32-byte value suitable for :class:`~cryptography.fernet.Fernet`.
    """
    if salt is None:
        salt = os.urandom(16)

    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=480_000,
    )
    raw_key = kdf.derive(password.encode("utf-8"))
    key = base64.urlsafe_b64encode(raw_key)
    return key, salt


def encrypt_value(value: str, key: bytes) -> str:
    """Encrypt a string value with Fernet.

    Args:
        value: The plaintext string to encrypt.
        key: A Fernet key (URL-safe base64-encoded 32-byte key).

    Returns:
        The Fernet token as a UTF-8 string.
    """
    f = Fernet(key)
    return f.encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_value(token: str, key: bytes) -> str:
    """Decrypt a Fernet token back to a plaintext string.

    Args:
        token: The Fernet token string produced by :func:`encrypt_value`.
        key: The same Fernet key used for encryption.

    Returns:
        The original plaintext string.

    Raises:
        cryptography.fernet.InvalidToken: If the token is invalid or the key
            does not match.
    """
    f = Fernet(key)
    return f.decrypt(token.encode("utf-8")).decode("utf-8")
