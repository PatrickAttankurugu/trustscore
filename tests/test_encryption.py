"""Tests for the encryption module."""
from app.security.encryption import encrypt_field, decrypt_field, hash_value


def test_encrypt_decrypt_roundtrip():
    key = "test-encryption-key-32-bytes-ok!"
    original = "sensitive data here"
    encrypted = encrypt_field(original, key)
    assert encrypted != original
    decrypted = decrypt_field(encrypted, key)
    assert decrypted == original


def test_different_keys_produce_different_ciphertext():
    key1 = "test-encryption-key-32-bytes-ok!"
    key2 = "another-encryption-key-32bytes-!"
    data = "test data"
    enc1 = encrypt_field(data, key1)
    enc2 = encrypt_field(data, key2)
    assert enc1 != enc2


def test_hash_value_consistency():
    value = "+233200000000"
    h1 = hash_value(value)
    h2 = hash_value(value)
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex digest


def test_hash_value_different_inputs():
    h1 = hash_value("input1")
    h2 = hash_value("input2")
    assert h1 != h2
