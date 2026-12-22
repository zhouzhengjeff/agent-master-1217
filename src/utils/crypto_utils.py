"""API Key 对称加密工具（Fernet / AES-128-CBC + HMAC）。

背景见 docs/design/db/DATABASE_DESIGN.md D5（`docs/adr/` 下没有加密相关的 ADR，
ADR-0001 讲的是 SQLite 外键 PRAGMA）。现约定：

- 库中密文统一带 `enc:` 前缀（便于识别与向后兼容明文旧数据）
- 密钥来自 Settings.ENCRYPTION_KEY（.env）；未配置时使用内置开发密钥并记警告，
  行为与 JWT SECRET_KEY 硬编码的现状一致——本地开发可用，生产必须外置
- decrypt 遇到不带前缀的值原样返回：存量未迁移的明文仍可读，不影响运行
"""
import base64
import logging

from cryptography.fernet import Fernet, InvalidToken

from src.core.config import get_settings

logger = logging.getLogger(__name__)

CIPHER_PREFIX = "enc:"

# 仅限本地开发的后备密钥（生成方式：Fernet.generate_key()）
_DEV_FALLBACK_KEY = b"j3WAbMhg-5YBmsabO3MJrrnIpCey0YQvRhbnaZbCw1M="


def _get_fernet() -> Fernet:
    key = (get_settings().ENCRYPTION_KEY or "").strip()
    if not key:
        logger.warning(
            "ENCRYPTION_KEY 未配置，API Key 加密使用内置开发密钥。"
            "生产环境必须在 .env 中设置 ENCRYPTION_KEY（Fernet 32字节 url-safe base64）"
        )
        key = _DEV_FALLBACK_KEY.decode()
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as e:
        raise RuntimeError(
            f"ENCRYPTION_KEY 无效（须为 Fernet 兼容的 32 字节 url-safe base64）: {e}"
        ) from e


def encrypt_api_key(plaintext: str) -> str:
    """明文 -> 'enc:' + base64 密文。空值原样返回。"""
    if not plaintext:
        return plaintext
    token = _get_fernet().encrypt(plaintext.encode())
    return CIPHER_PREFIX + token.decode()


def decrypt_api_key(stored: str | None) -> str | None:
    """'enc:' 密文 -> 明文。无前缀的值视为历史明文，原样返回。"""
    if not stored:
        return stored
    if not stored.startswith(CIPHER_PREFIX):
        return stored  # 历史明文数据，未迁移
    try:
        return _get_fernet().decrypt(stored[len(CIPHER_PREFIX):].encode()).decode()
    except InvalidToken:
        # 密钥换过或数据损坏：返回 None 而不是抛错，避免整个列表接口挂掉
        logger.error("API Key 解密失败：密钥不匹配或数据损坏")
        return None


def is_encrypted(stored: str | None) -> bool:
    return bool(stored) and stored.startswith(CIPHER_PREFIX)
