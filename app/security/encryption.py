"""
AES-256 field-level encryption using Fernet with PBKDF2-derived keys.

Provides encrypt/decrypt for PII fields and SHA-256 hashing for
pseudonymous identifiers like phone numbers.
"""

import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

# Fixed salt for deterministic key derivation from the same encryption_key.
# In production, this should be stored alongside the encryption_key setting.
_KDF_SALT = b"trustscore-field-encryption-v1"
_KDF_ITERATIONS = 480_000


def _derive_fernet_key(encryption_key: str) -> bytes:
    """Derive a 32-byte Fernet-compatible key from a passphrase using PBKDF2."""
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_KDF_SALT,
        iterations=_KDF_ITERATIONS,
    )
    raw = kdf.derive(encryption_key.encode("utf-8"))
    return base64.urlsafe_b64encode(raw)


def _get_fernet(key: str) -> Fernet:
    """Build a Fernet instance from the application encryption key."""
    derived = _derive_fernet_key(key)
    return Fernet(derived)


def encrypt_field(value: str, key: str) -> str:
    """Encrypt a plaintext string value using Fernet (AES-128-CBC under the hood).

    Args:
        value: The plaintext string to encrypt.
        key: The application encryption key (from settings.encryption_key).

    Returns:
        A URL-safe base64-encoded ciphertext string that can be stored in a
        text column.
    """
    if not value:
        return value
    f = _get_fernet(key)
    token = f.encrypt(value.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_field(encrypted: str, key: str) -> str:
    """Decrypt a Fernet-encrypted string back to plaintext.

    Args:
        encrypted: The ciphertext produced by ``encrypt_field``.
        key: The same application encryption key used for encryption.

    Returns:
        The original plaintext string.

    Raises:
        cryptography.fernet.InvalidToken: If the key is wrong or the data is
            corrupted / tampered with.
    """
    if not encrypted:
        return encrypted
    f = _get_fernet(key)
    plaintext = f.decrypt(encrypted.encode("utf-8"))
    return plaintext.decode("utf-8")


def hash_value(value: str) -> str:
    """Produce a deterministic SHA-256 hex digest of a value.

    Use this for pseudonymous identifiers (phone numbers, national IDs) where
    you need equality checks but never need to recover the original value.

    Args:
        value: The plaintext to hash (e.g. a phone number).

    Returns:
        A 64-character lowercase hex string.
    """
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
