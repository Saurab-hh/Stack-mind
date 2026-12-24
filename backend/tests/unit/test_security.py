import pytest

from app.core.observability import estimate_llm_cost_usd
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    verify_password,
)


def test_password_hashing_roundtrip() -> None:
    hashed = hash_password("S3cur3P@ssword!")
    assert hashed != "S3cur3P@ssword!"
    assert verify_password("S3cur3P@ssword!", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_jwt_roundtrip() -> None:
    token = create_access_token(subject="user-123")
    decoded = decode_access_token(token)
    assert decoded["sub"] == "user-123"


def test_fernet_secret_encryption_roundtrip() -> None:
    raw = "gho_example_secret_token_12345"
    encrypted = encrypt_secret(raw)
    assert encrypted != raw
    assert decrypt_secret(encrypted) == raw


def test_decrypt_invalid_token_raises() -> None:
    with pytest.raises(ValueError, match="Failed to decrypt"):
        decrypt_secret("not-a-valid-ciphertext")


def test_cost_estimation() -> None:
    cost = estimate_llm_cost_usd("gemini-2.5-flash", prompt_tokens=1000, completion_tokens=500)
    assert cost > 0
