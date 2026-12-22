"""c3_c4 状态CHECK约束与models供应商RESTRICT

Revision ID: 5b3af842ea57
Revises: 3d225411f548
Create Date: 2026-12-18 16:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5b3af842ea57'
down_revision: Union[str, Sequence[str], None] = '3d225411f548'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (表, 列, 允许取值) —— 与 DATABASE_DESIGN.md §2.5 状态机一致
# models 不在此列：它的 CHECK 与 C4 的外键改造合并为一次表重建（见 upgrade 末尾）
_ENUM_CHECKS = [
    # 各表 status
    ("agents", "status", ("draft", "active", "inactive", "error")),
    ("model_providers", "status", ("connected", "disconnected", "error")),
    ("prompts", "status", ("draft", "published")),
    ("tools", "status", ("enabled", "disabled", "error")),
    ("knowledge_bases", "status", ("empty", "indexing", "ready", "error")),
    ("documents", "status", ("pending", "processing", "completed", "failed")),
    # 类型/策略列
    ("model_providers", "type", ("openai", "anthropic", "aliyun", "azure", "local", "custom")),
    ("agents", "type", ("conversation", "tool", "analysis", "creative", "workflow")),
    ("tools", "type", ("builtin", "http_api", "custom_function")),
    ("knowledge_bases", "chunk_method", ("fixed", "sentence", "paragraph")),
    ("knowledge_bases", "retrieval_strategy", ("vector", "fulltext", "hybrid")),
]

_MODELS_STATUS_VALUES = ("available", "unavailable", "rate_limited")


def _check_sql(col: str, values: tuple) -> str:
    return f"{col} IN ({', '.join(repr(v) for v in values)})"


# SQLite 里既有外键是匿名的（早期迁移由 create_table 直接建出，未走命名约定）。
# batch_alter_table 需要 naming_convention 才能反射出可定位的约束名：
#   - fk 用 fk_<表>_<列>，于是 models 的匿名外键反射为 fk_models_provider_id，可被 drop_constraint 定位
#   - ck 直接透传给定名字。若写成 "ck_%(table_name)s_%(constraint_name)s"，
#     会把已带前缀的 ck_agents_status 变成 ck_agents_ck_agents_status，downgrade 就找不到了。
_SQLITE_NAMING = {
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "%(constraint_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


def upgrade() -> None:
    """Upgrade schema."""
    dialect = op.get_bind().dialect.name

    # ---------- C3: 枚举 CHECK ----------
    # SQLite 不能 ALTER TABLE ADD CONSTRAINT，用 batch_alter_table 表重建；
    # 已由实库 agent_versions 的 batch 重建验证：FK / UNIQUE / 索引都会保留。
    for table, col, values in _ENUM_CHECKS:
        name = f"ck_{table}_{col}"
        if dialect == 'sqlite':
            with op.batch_alter_table(table, naming_convention=_SQLITE_NAMING) as batch_op:
                batch_op.create_check_constraint(name, _check_sql(col, values))
        else:
            op.create_check_constraint(name, table, _check_sql(col, values))

    # ---------- models：CHECK + 外键 ON DELETE 改 RESTRICT，合并为一次重建 ----------
    # SQLite 只能在 batch 重建时改外键；顺带把 models.status 的 CHECK 也放这里，
    # 避免对同一张表重建两次。
    models_ck = _check_sql("status", _MODELS_STATUS_VALUES)
    if dialect == 'sqlite':
        with op.batch_alter_table('models', naming_convention=_SQLITE_NAMING) as batch_op:
            batch_op.drop_constraint('fk_models_provider_id', type_='foreignkey')
            batch_op.create_foreign_key(
                'fk_models_provider',
                'model_providers',
                ['provider_id'],
                ['id'],
                ondelete='RESTRICT'
            )
            batch_op.create_check_constraint('ck_models_status', models_ck)
    else:
        op.drop_constraint('models_ibfk_1', 'models', type_='foreignkey')
        op.create_foreign_key(
            'fk_models_provider',
            'models', 'model_providers',
            ['provider_id'], ['id'],
            ondelete='RESTRICT'
        )
        op.create_check_constraint('ck_models_status', 'models', models_ck)


def downgrade() -> None:
    """Downgrade schema."""
    dialect = op.get_bind().dialect.name

    # 回滚 models（CASCADE 还原 + CHECK 删除）
    if dialect == 'sqlite':
        with op.batch_alter_table('models', naming_convention=_SQLITE_NAMING) as batch_op:
            batch_op.drop_constraint('fk_models_provider', type_='foreignkey')
            batch_op.create_foreign_key(
                'fk_models_provider_id',
                'model_providers',
                ['provider_id'],
                ['id'],
                ondelete='CASCADE'
            )
            batch_op.drop_constraint('ck_models_status', type_='check')
    else:
        op.drop_constraint('fk_models_provider', 'models', type_='foreignkey')
        op.create_foreign_key(
            'models_ibfk_1',
            'models', 'model_providers',
            ['provider_id'], ['id'],
            ondelete='CASCADE'
        )
        op.drop_constraint('ck_models_status', 'models', type_='check')

    # 回滚 C3（删除 CHECK）
    for table, col, _ in _ENUM_CHECKS:
        name = f"ck_{table}_{col}"
        if dialect == 'sqlite':
            with op.batch_alter_table(table, naming_convention=_SQLITE_NAMING) as batch_op:
                batch_op.drop_constraint(name, type_='check')
        else:
            op.drop_constraint(name, table, type_='check')
