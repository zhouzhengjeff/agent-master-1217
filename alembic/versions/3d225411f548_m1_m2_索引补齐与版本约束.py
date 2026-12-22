"""m1_m2_索引补齐与版本约束

Revision ID: 3d225411f548
Revises: d858feccac09
Create Date: 2026-12-18 16:01:27.110314

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


# revision identifiers, used by Alembic.
revision: str = '3d225411f548'
down_revision: Union[str, Sequence[str], None] = 'd858feccac09'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    dialect = op.get_bind().dialect.name

    # ---------- M1: 索引补齐（全方言通用） ----------
    # 索引不需要 batch 模式，直接建
    op.create_index('ix_agent_versions_agent_id', 'agent_versions', ['agent_id'], unique=False)
    op.create_index(op.f('ix_agents_model_id'), 'agents', ['model_id'], unique=False)
    op.create_index(op.f('ix_agents_status'), 'agents', ['status'], unique=False)
    op.create_index(op.f('ix_agents_type'), 'agents', ['type'], unique=False)
    op.create_index(op.f('ix_documents_knowledge_base_id'), 'documents', ['knowledge_base_id'], unique=False)
    op.create_index(op.f('ix_documents_status'), 'documents', ['status'], unique=False)
    op.create_index(op.f('ix_knowledge_bases_status'), 'knowledge_bases', ['status'], unique=False)
    op.create_index(op.f('ix_model_providers_status'), 'model_providers', ['status'], unique=False)
    op.create_index(op.f('ix_model_providers_type'), 'model_providers', ['type'], unique=False)
    op.create_index(op.f('ix_models_provider_id'), 'models', ['provider_id'], unique=False)
    op.create_index(op.f('ix_models_status'), 'models', ['status'], unique=False)
    op.create_index('ix_prompt_versions_prompt_id', 'prompt_versions', ['prompt_id'], unique=False)
    op.create_index(op.f('ix_prompts_category'), 'prompts', ['category'], unique=False)
    op.create_index('ix_segments_document_id_position', 'segments', ['document_id', 'position'], unique=False)
    op.create_index('ix_segments_kb_id', 'segments', ['knowledge_base_id'], unique=False)
    op.create_index(op.f('ix_tools_status'), 'tools', ['status'], unique=False)
    op.create_index(op.f('ix_tools_type'), 'tools', ['type'], unique=False)

    # ---------- C1: 版本号 UNIQUE（SQLite 需 batch 模式） ----------
    if dialect == 'sqlite':
        with op.batch_alter_table('agent_versions') as batch_op:
            batch_op.create_unique_constraint('uq_agent_version', ['agent_id', 'version'])
        with op.batch_alter_table('prompt_versions') as batch_op:
            batch_op.create_unique_constraint('uq_prompt_version', ['prompt_id', 'version'])
    else:
        op.create_unique_constraint('uq_agent_version', 'agent_versions', ['agent_id', 'version'])
        op.create_unique_constraint('uq_prompt_version', 'prompt_versions', ['prompt_id', 'version'])

    # ---------- M2: 版本表 single-current 约束（按方言分支） ----------
    if dialect == 'sqlite':
        # SQLite 支持部分唯一索引
        op.execute(text(
            "CREATE UNIQUE INDEX uq_agent_current ON agent_versions (agent_id) WHERE is_current = 1"
        ))
        op.execute(text(
            "CREATE UNIQUE INDEX uq_prompt_current ON prompt_versions (prompt_id) WHERE is_current = 1"
        ))
    elif dialect == 'mysql':
        # MySQL 8.0+：生成列 + UNIQUE
        op.execute(text(
            "ALTER TABLE agent_versions "
            "ADD COLUMN current_marker BIGINT "
            "GENERATED ALWAYS AS (IF(is_current, agent_id, NULL)) STORED"
        ))
        op.execute(text(
            "ALTER TABLE prompt_versions "
            "ADD COLUMN current_marker BIGINT "
            "GENERATED ALWAYS AS (IF(is_current, prompt_id, NULL)) STORED"
        ))
        op.create_unique_constraint('uq_agent_current', 'agent_versions', ['current_marker'])
        op.create_unique_constraint('uq_prompt_current', 'prompt_versions', ['current_marker'])
    else:
        # PostgreSQL 等：直接部分唯一索引
        op.execute(text(
            "CREATE UNIQUE INDEX uq_agent_current ON agent_versions (agent_id) WHERE is_current"
        ))
        op.execute(text(
            "CREATE UNIQUE INDEX uq_prompt_current ON prompt_versions (prompt_id) WHERE is_current"
        ))

    # ---------- C4: models.provider_id ON DELETE CASCADE -> RESTRICT ----------
    # SQLite 无法直接 ALTER 外键 ON DELETE，需表重建；这里仅对 MySQL/PostgreSQL
    if dialect != 'sqlite':
        # 先删旧 FK（名字需与当前实库一致，通常是 models_ibfk_1）
        op.drop_constraint('models_ibfk_1', 'models', type_='foreignkey')
        op.create_foreign_key(
            'fk_models_provider',
            'models', 'model_providers',
            ['provider_id'], ['id'],
            ondelete='RESTRICT'
        )


def downgrade() -> None:
    """Downgrade schema."""
    dialect = op.get_bind().dialect.name

    # 先回滚 C4
    if dialect != 'sqlite':
        op.drop_constraint('fk_models_provider', 'models', type_='foreignkey')
        op.create_foreign_key(
            'models_ibfk_1',
            'models', 'model_providers',
            ['provider_id'], ['id'],
            ondelete='CASCADE'
        )

    # 回滚 single-current 约束
    if dialect == 'sqlite':
        op.execute(text("DROP INDEX uq_agent_current"))
        op.execute(text("DROP INDEX uq_prompt_current"))
    elif dialect == 'mysql':
        op.drop_constraint('uq_agent_current', 'agent_versions', type_='unique')
        op.drop_constraint('uq_prompt_current', 'prompt_versions', type_='unique')
        op.drop_column('agent_versions', 'current_marker')
        op.drop_column('prompt_versions', 'current_marker')
    else:
        op.execute(text("DROP INDEX uq_agent_current"))
        op.execute(text("DROP INDEX uq_prompt_current"))

    # 回滚 C1 版本号 UNIQUE（SQLite 需 batch 模式）
    if dialect == 'sqlite':
        with op.batch_alter_table('agent_versions') as batch_op:
            batch_op.drop_constraint('uq_agent_version', type_='unique')
        with op.batch_alter_table('prompt_versions') as batch_op:
            batch_op.drop_constraint('uq_prompt_version', type_='unique')
    else:
        op.drop_constraint('uq_agent_version', 'agent_versions', type_='unique')
        op.drop_constraint('uq_prompt_version', 'prompt_versions', type_='unique')

    # 回滚 M1 索引
    op.drop_index(op.f('ix_tools_type'), table_name='tools')
    op.drop_index(op.f('ix_tools_status'), table_name='tools')
    op.drop_index('ix_segments_kb_id', table_name='segments')
    op.drop_index('ix_segments_document_id_position', table_name='segments')
    op.drop_index(op.f('ix_prompts_category'), table_name='prompts')
    op.drop_index('ix_prompt_versions_prompt_id', table_name='prompt_versions')
    op.drop_index(op.f('ix_models_status'), table_name='models')
    op.drop_index(op.f('ix_models_provider_id'), table_name='models')
    op.drop_index(op.f('ix_model_providers_type'), table_name='model_providers')
    op.drop_index(op.f('ix_model_providers_status'), table_name='model_providers')
    op.drop_index(op.f('ix_knowledge_bases_status'), table_name='knowledge_bases')
    op.drop_index(op.f('ix_documents_status'), table_name='documents')
    op.drop_index(op.f('ix_documents_knowledge_base_id'), table_name='documents')
    op.drop_index(op.f('ix_agents_type'), table_name='agents')
    op.drop_index(op.f('ix_agents_status'), table_name='agents')
    op.drop_index(op.f('ix_agents_model_id'), table_name='agents')
    op.drop_index('ix_agent_versions_agent_id', table_name='agent_versions')
