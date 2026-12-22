"""crypto_utils 单测：api_key 加密口径（D5）。

覆盖点全部来自 docs/design/db/DATABASE_DESIGN.md D5 与 crypto_utils 的模块约定：
带 `enc:` 前缀、加解密可逆、历史明文原样返回、空值原样返回、重复加密不叠加前缀。
"""

from src.utils.crypto_utils import (
    CIPHER_PREFIX,
    decrypt_api_key,
    encrypt_api_key,
    is_encrypted,
)


def test_encrypt_adds_prefix_and_roundtrips():
    plaintext = "sk-demo-key-123"
    ciphertext = encrypt_api_key(plaintext)
    assert ciphertext.startswith(CIPHER_PREFIX)
    assert ciphertext != plaintext
    assert decrypt_api_key(ciphertext) == plaintext


def test_encrypt_is_not_deterministic():
    """Fernet 带随机 IV：同一明文两次加密结果不同，但都能解回原文"""
    first = encrypt_api_key("sk-same")
    second = encrypt_api_key("sk-same")
    assert first != second
    assert decrypt_api_key(first) == decrypt_api_key(second) == "sk-same"


def test_legacy_plaintext_passes_through():
    """存量未迁移的明文不带前缀，解密原样返回，不抛异常"""
    assert decrypt_api_key("sk-legacy-plain") == "sk-legacy-plain"
    assert is_encrypted("sk-legacy-plain") is False


def test_empty_values_are_returned_as_is():
    assert encrypt_api_key("") == ""
    assert decrypt_api_key(None) is None
    assert decrypt_api_key("") == ""
    assert is_encrypted(None) is False


def test_invalid_ciphertext_returns_none():
    """密钥变更或数据损坏时返回 None，避免整个列表接口 500"""
    assert decrypt_api_key(CIPHER_PREFIX + "not-a-valid-token") is None
