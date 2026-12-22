"""d5_回填加密存量api_key

Revision ID: 0d5e3b3e5bf3
Revises: 5b3af842ea57
Create Date: 2026-12-19 17:05:00.000000

把 model_providers.api_key 里的存量明文改为 'enc:' 前缀密文（D5）。
不带前缀的值视为明文并加密；已带前缀的跳过（幂等）。

"""
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text
from src.utils.crypto_utils import encrypt_api_key, decrypt_api_key, is_encrypted


# revision identifiers, used by Alembic.
revision: str = '0d5e3b3e5bf3'
down_revision: Union[str, Sequence[str], None] = '5b3af842ea57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(
        text("SELECT id, api_key FROM model_providers WHERE api_key IS NOT NULL")
    ).fetchall()
    for row_id, api_key in rows:
        if is_encrypted(api_key):
            continue
        encrypted = encrypt_api_key(api_key)
        conn.execute(
            text("UPDATE model_providers SET api_key = :k WHERE id = :i"),
            {"k": encrypted, "i": row_id},
        )


def downgrade() -> None:
    """解密回明文（仅当本环境密钥未变时才可能成功）。"""
    conn = op.get_bind()
    rows = conn.execute(
        text("SELECT id, api_key FROM model_providers WHERE api_key LIKE 'enc:%'")
    ).fetchall()
    for row_id, api_key in rows:
        plain = decrypt_api_key(api_key)
        if plain is not None:
            conn.execute(
                text("UPDATE model_providers SET api_key = :k WHERE id = :i"),
                {"k": plain, "i": row_id},
            )
