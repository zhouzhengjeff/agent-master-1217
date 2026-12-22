-- ============================================================================
-- 融创 Agent 平台 · 目标 Schema DDL (v1.0 草案)
--
-- 用途：作为 docs/design/db/DATABASE_DESIGN.md 的可执行对照物。
--       §A 是新增表的 DDL（M3，可直接执行）
--       §B 是给既有 15 张表补的索引（M1，可直接执行）
--       §C 是给既有表补的约束（M2，SQLite 侧需表重建，见每段注释）
--
-- 方言约定：
--   本文件以 MySQL 8.0+ 语法书写（utf8mb4）。SQLite 侧由 SQLAlchemy/Alembic 生成，
--   差异集中在三处：
--     1) `ON UPDATE CURRENT_TIMESTAMP` SQLite 不支持 -> 由 TimestampMixin 的
--        onupdate=func.now() 在 ORM 层承担
--     2) SQLite 不能 ALTER TABLE ADD CONSTRAINT / 改 ON DELETE 子句 -> §C 在 SQLite
--        侧必须"建新表-拷数据-改名-删旧表"
--     3) SQLite 必须 `PRAGMA foreign_keys=ON`，否则本文件所有 ON DELETE 都不生效
--
-- 命名：表 snake_case 复数；索引 idx_<table>_<cols>；唯一索引 uq_<table>_<cols>；
--       约束 fk_/ck_/uq_<table>_<语义>
-- ============================================================================


-- ============================================================================
-- §A 新增 7 张表（UI 原型反推；排期见设计文档 §5 / 开放项 O3）
-- ============================================================================

-- ---- conversations：一次完整对话会话 --------------------------------------
-- 说明：status 默认 running；satisfaction 为 1..5 的用户评分，可空（未评分）
CREATE TABLE conversations (
    id                BIGINT       NOT NULL AUTO_INCREMENT,
    agent_id          BIGINT       NOT NULL,
    user_id           BIGINT       NOT NULL,
    title             VARCHAR(500) NULL     COMMENT '首轮消息摘要或自动生成标题',
    message_count     INT          NOT NULL DEFAULT 0,
    total_tokens      INT          NOT NULL DEFAULT 0,
    total_duration_ms INT          NOT NULL DEFAULT 0,
    status            VARCHAR(20)  NOT NULL DEFAULT 'running'
        COMMENT 'running/completed/failed',
    satisfaction      TINYINT      NULL     COMMENT '用户满意度 1-5，NULL=未评分',
    started_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at          DATETIME     NULL,
    created_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT ck_conversations_status
        CHECK (status IN ('running','completed','failed')),
    CONSTRAINT ck_conversations_satisfaction
        CHECK (satisfaction IS NULL OR satisfaction BETWEEN 1 AND 5),
    -- RESTRICT：会话是运营与审计依据，不应因删除 Agent/用户 而消失
    CONSTRAINT fk_conversations_agent FOREIGN KEY (agent_id)
        REFERENCES agents(id) ON DELETE RESTRICT,
    CONSTRAINT fk_conversations_user FOREIGN KEY (user_id)
        REFERENCES users(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_conversations_agent_started ON conversations (agent_id, started_at);
CREATE INDEX idx_conversations_user_started  ON conversations (user_id, started_at);
CREATE INDEX idx_conversations_status        ON conversations (status);
CREATE INDEX idx_conversations_started       ON conversations (started_at);


-- ---- messages：会话内的单条消息 -------------------------------------------
-- 说明：sequence 从 1 递增，用于稳定排序（避免依赖 id 顺序假设）
--       tool_calls 为数组：[{name, arguments, result, duration_ms}]
CREATE TABLE messages (
    id              BIGINT      NOT NULL AUTO_INCREMENT,
    conversation_id BIGINT      NOT NULL,
    sequence        INT         NOT NULL COMMENT '在会话中的顺序，从1开始',
    role            VARCHAR(20) NOT NULL COMMENT 'user/assistant/tool/system',
    content         TEXT        NOT NULL,
    token_count     INT         NOT NULL DEFAULT 0,
    tool_calls      JSON        NULL     COMMENT '工具调用详情数组',
    duration_ms     INT         NULL,
    created_at      DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT ck_messages_role
        CHECK (role IN ('user','assistant','tool','system')),
    CONSTRAINT uq_messages_sequence UNIQUE (conversation_id, sequence),
    CONSTRAINT fk_messages_conversation FOREIGN KEY (conversation_id)
        REFERENCES conversations(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 注：uq_messages_sequence 已覆盖 (conversation_id, sequence) 的按会话取消息查询，
--     不再单独建 idx_messages_conversation（避免冗余索引）。


-- ---- api_keys：系统级 API 密钥 --------------------------------------------
-- 说明：只存 hash 与用于人工识别的前缀，不存明文（与 provider.api_key 同一原则）
--       scopes 直接复用权限编码体系，例如 ["chat","knowledge:read","analytics:read"]
CREATE TABLE api_keys (
    id           BIGINT       NOT NULL AUTO_INCREMENT,
    name         VARCHAR(200) NOT NULL,
    key_hash     VARCHAR(255) NOT NULL COMMENT '密钥的哈希值，不存明文',
    key_prefix   VARCHAR(20)  NOT NULL COMMENT '用于识别与检索的前缀，如 sk-ab12cd34',
    scopes       JSON         NOT NULL COMMENT '作用域数组，取值复用 permission code',
    status       VARCHAR(20)  NOT NULL DEFAULT 'active' COMMENT 'active/expired/revoked',
    expires_at   DATETIME     NULL,
    last_used_at DATETIME     NULL,
    revoked_at   DATETIME     NULL,
    created_by   BIGINT       NOT NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT ck_api_keys_status CHECK (status IN ('active','expired','revoked')),
    CONSTRAINT uq_api_keys_prefix UNIQUE (key_prefix),
    CONSTRAINT fk_api_keys_created_by FOREIGN KEY (created_by)
        REFERENCES users(id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_api_keys_status  ON api_keys (status);
CREATE INDEX idx_api_keys_expires ON api_keys (expires_at);


-- ---- audit_logs：操作审计 --------------------------------------------------
-- 说明：只追加、不更新，因此无 updated_at；user_id 为 NULL 表示系统自动动作
--       资源用 (resource_type, resource_id) 软引用，不建 FK：
--       被审计对象可能已被删除，审计记录必须比业务数据活得更久
CREATE TABLE audit_logs (
    id            BIGINT       NOT NULL AUTO_INCREMENT,
    user_id       BIGINT       NULL     COMMENT 'NULL 表示系统自动操作',
    action        VARCHAR(50)  NOT NULL COMMENT 'create/update/delete/publish/rollback/enable/disable/login/logout',
    resource_type VARCHAR(50)  NOT NULL COMMENT 'agent/prompt/model/provider/knowledge_base/document/tool/user/role/permission/api_key',
    resource_id   BIGINT       NULL,
    before_values JSON         NULL COMMENT '变更前快照',
    after_values  JSON         NULL COMMENT '变更后快照',
    ip_address    VARCHAR(45)  NULL     COMMENT 'IPv4/IPv6',
    user_agent    VARCHAR(500) NULL,
    result        VARCHAR(20)  NOT NULL COMMENT 'success/failed',
    error_message TEXT         NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT ck_audit_result CHECK (result IN ('success','failed')),
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id)
        REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_audit_user_created   ON audit_logs (user_id, created_at);
CREATE INDEX idx_audit_resource       ON audit_logs (resource_type, resource_id);
CREATE INDEX idx_audit_action         ON audit_logs (action);
CREATE INDEX idx_audit_created        ON audit_logs (created_at);


-- ---- alerts：系统告警实例 --------------------------------------------------
-- 说明：本表存"告警实例"，不存"告警规则定义"。是否需要 alert_rules 表待定
CREATE TABLE alerts (
    id              BIGINT       NOT NULL AUTO_INCREMENT,
    rule_name       VARCHAR(200) NOT NULL,
    severity        VARCHAR(20)  NOT NULL COMMENT 'info/warning/critical',
    title           VARCHAR(500) NOT NULL,
    message         TEXT         NOT NULL,
    status          VARCHAR(20)  NOT NULL DEFAULT 'firing'
        COMMENT 'firing/acknowledged/resolved',
    source          VARCHAR(100) NULL     COMMENT '触发来源: agent/monitor/system/cost/quota',
    metadata        JSON         NULL     COMMENT '{metric, threshold, current_value, ...}',
    acknowledged_by BIGINT       NULL,
    acknowledged_at DATETIME     NULL,
    resolved_at     DATETIME     NULL,
    fired_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT ck_alerts_severity CHECK (severity IN ('info','warning','critical')),
    CONSTRAINT ck_alerts_status   CHECK (status IN ('firing','acknowledged','resolved')),
    CONSTRAINT fk_alerts_ack_by FOREIGN KEY (acknowledged_by)
        REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_alerts_status_fired ON alerts (status, fired_at);
CREATE INDEX idx_alerts_severity     ON alerts (severity);
CREATE INDEX idx_alerts_rule         ON alerts (rule_name);


-- ---- system_settings：系统级全局配置 ---------------------------------------
-- 说明：列名用 setting_key —— `key` 在 MySQL 是保留字，`value` 也建议避开；
--       SQLite 侧同样用 setting_key，保持双方言同名
CREATE TABLE system_settings (
    id           BIGINT       NOT NULL AUTO_INCREMENT,
    setting_key  VARCHAR(200) NOT NULL,
    setting_value JSON        NOT NULL COMMENT '统一 JSON：字符串/数字/布尔/对象/数组',
    description  VARCHAR(500) NULL,
    is_public    BOOLEAN      NOT NULL DEFAULT FALSE COMMENT '是否允许前端读取（非敏感）',
    created_by   BIGINT       NULL,
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT uq_sys_settings_key UNIQUE (setting_key),
    CONSTRAINT fk_sys_settings_created_by FOREIGN KEY (created_by)
        REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX idx_sys_settings_public ON system_settings (is_public);


-- ---- user_preferences：当前登录用户的个人偏好 ------------------------------
CREATE TABLE user_preferences (
    id         BIGINT       NOT NULL AUTO_INCREMENT,
    user_id    BIGINT       NOT NULL,
    pref_key   VARCHAR(200) NOT NULL,
    pref_value JSON         NOT NULL,
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT uq_user_pref UNIQUE (user_id, pref_key),
    CONSTRAINT fk_user_pref_user FOREIGN KEY (user_id)
        REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 注：uq_user_pref 的最左前缀 user_id 已覆盖"按用户取全部偏好"，不另建 idx。


-- ============================================================================
-- §B 给既有 15 张表补索引（M1）—— 当前实库一个外键索引都没有
-- ============================================================================

-- models
CREATE INDEX idx_models_provider ON models (provider_id);
CREATE INDEX idx_models_status   ON models (status);

-- documents
CREATE INDEX idx_documents_kb      ON documents (knowledge_base_id);
CREATE INDEX idx_documents_status  ON documents (status);

-- segments
CREATE INDEX idx_segments_kb        ON segments (knowledge_base_id);
CREATE INDEX idx_segments_doc_pos   ON segments (document_id, position);
-- 注：idx_segments_doc_pos 覆盖"按文档有序取分段"，不另建 document_id 单列索引

-- knowledge_bases
CREATE INDEX idx_kb_status ON knowledge_bases (status);

-- model_providers
CREATE INDEX idx_provider_type   ON model_providers (type);
CREATE INDEX idx_provider_status ON model_providers (status);

-- prompts
CREATE INDEX idx_prompts_category ON prompts (category);

-- tools
CREATE INDEX idx_tools_status ON tools (status);
CREATE INDEX idx_tools_type   ON tools (type);

-- agents
CREATE INDEX idx_agents_status ON agents (status);
CREATE INDEX idx_agents_type   ON agents (type);
CREATE INDEX idx_agents_model  ON agents (model_id);

-- prompt_versions / agent_versions
CREATE INDEX idx_prompt_versions_prompt ON prompt_versions (prompt_id);
CREATE INDEX idx_agent_versions_agent   ON agent_versions (agent_id);


-- ============================================================================
-- §C 给既有表补约束（M2）—— SQLite 侧需要表重建，MySQL 侧可直接 ALTER
-- ============================================================================

-- C1. 版本号唯一（当前完全缺失，属最高优先级的数据完整性缺口）
ALTER TABLE agent_versions
    ADD CONSTRAINT uq_agent_version UNIQUE (agent_id, version);
ALTER TABLE prompt_versions
    ADD CONSTRAINT uq_prompt_version UNIQUE (prompt_id, version);

-- C2. 每个父本最多一条 is_current
--     MySQL 没有部分唯一索引，用生成列把"当前版本"变成可约束的标量：
ALTER TABLE agent_versions
    ADD COLUMN current_marker BIGINT
        GENERATED ALWAYS AS (IF(is_current, agent_id, NULL)) STORED,
    ADD CONSTRAINT uq_agent_current UNIQUE (current_marker);
ALTER TABLE prompt_versions
    ADD COLUMN current_marker BIGINT
        GENERATED ALWAYS AS (IF(is_current, prompt_id, NULL)) STORED,
    ADD CONSTRAINT uq_prompt_current UNIQUE (current_marker);
--     SQLite 侧等价写法（部分唯一索引，SQLite 支持）：
--     CREATE UNIQUE INDEX uq_agent_current  ON agent_versions (agent_id) WHERE is_current = 1;
--     CREATE UNIQUE INDEX uq_prompt_current ON prompt_versions (prompt_id) WHERE is_current = 1;

-- C3. 状态枚举 CHECK
--     SQLite 不能 ALTER TABLE ADD CONSTRAINT -> 需要重建表；建议只对"确实出问题"的表先做
ALTER TABLE agents           ADD CONSTRAINT ck_agents_status     CHECK (status IN ('draft','active','inactive','error'));
ALTER TABLE models           ADD CONSTRAINT ck_models_status     CHECK (status IN ('available','unavailable','rate_limited'));
ALTER TABLE model_providers  ADD CONSTRAINT ck_provider_status   CHECK (status IN ('connected','disconnected','error'));
ALTER TABLE prompts          ADD CONSTRAINT ck_prompts_status    CHECK (status IN ('draft','published'));
ALTER TABLE tools            ADD CONSTRAINT ck_tools_status      CHECK (status IN ('enabled','disabled','error'));
ALTER TABLE knowledge_bases  ADD CONSTRAINT ck_kb_status         CHECK (status IN ('empty','indexing','ready','error'));
ALTER TABLE documents        ADD CONSTRAINT ck_documents_status  CHECK (status IN ('pending','processing','completed','failed'));
ALTER TABLE model_providers ADD CONSTRAINT ck_provider_type   CHECK (type IN ('openai','anthropic','aliyun','azure','local','custom'));
ALTER TABLE agents           ADD CONSTRAINT ck_agents_type       CHECK (type IN ('conversation','tool','analysis','creative','workflow'));
ALTER TABLE tools            ADD CONSTRAINT ck_tools_type        CHECK (type IN ('builtin','http_api','custom_function'));
ALTER TABLE knowledge_bases  ADD CONSTRAINT ck_kb_chunk_method   CHECK (chunk_method IN ('fixed','sentence','paragraph'));
ALTER TABLE knowledge_bases  ADD CONSTRAINT ck_kb_retrieval      CHECK (retrieval_strategy IN ('vector','fulltext','hybrid'));
ALTER TABLE knowledge_bases  ADD CONSTRAINT ck_kb_similarity     CHECK (similarity_threshold >= 0 AND similarity_threshold <= 1);
ALTER TABLE models           ADD CONSTRAINT ck_models_price      CHECK (input_price >= 0 AND output_price >= 0);
ALTER TABLE models           ADD CONSTRAINT ck_models_ctx        CHECK (context_length > 0);

-- C4. ON DELETE 策略修正：删供应商不应静默删掉它下面的模型
--     现状 CASCADE -> 目标 RESTRICT
--     SQLite 侧无法 ALTER，只能在重建表时改 DDL
ALTER TABLE models DROP FOREIGN KEY models_ibfk_1;
ALTER TABLE models
    ADD CONSTRAINT fk_models_provider FOREIGN KEY (provider_id)
        REFERENCES model_providers(id) ON DELETE RESTRICT;

-- C5. similarity_threshold 从 FLOAT 改 NUMERIC(3,2)
--     不直接 alter_column：按"加新列 -> 双写 -> 回填 -> 换名 -> 弃旧列"五步走
--     见 DATABASE_DESIGN.md §4.1 与 sqlalchemy-alembic 规则 change-column-type


-- ============================================================================
-- §D 待定项对应的 DDL（需用户裁定后才写入，见 DATABASE_DESIGN.md §6）
-- ============================================================================

-- O1. Agent 与 Prompt/Tool/KnowledgeBase 的关系是否从 config JSON 改为关联表：
-- CREATE TABLE agent_tool_links (
--     agent_id    BIGINT NOT NULL,
--     tool_id     BIGINT NOT NULL,
--     sort_order  INT    NOT NULL DEFAULT 0,
--     PRIMARY KEY (agent_id, tool_id),
--     FOREIGN KEY (agent_id) REFERENCES agents(id)  ON DELETE CASCADE,
--     FOREIGN KEY (tool_id)  REFERENCES tools(id)   ON DELETE RESTRICT
-- );
-- CREATE TABLE agent_knowledge_links ( ... 同构，knowledge_base_id ... );
-- CREATE TABLE agent_prompt_links   ( ... 同构，prompt_id ... );

-- O2. segments 的向量存储（方案未定，下方三种都可行但含义不同）：
-- (a) 同表 BLOB：ALTER TABLE segments ADD COLUMN embedding BLOB;      -- SQLite/MySQL 可存，但无法算相似度
-- (b) 外部向量库：数据库只存 segment_id 作为映射键，向量不落本库
-- (c) PostgreSQL + pgvector：ALTER TABLE segments ADD COLUMN embedding vector(1536);
--                            CREATE INDEX ON segments USING hnsw (embedding vector_cosine_ops);

-- O4. created_by 统一为 user_id 外键（M4，需 API 层先开始传 current_user）：
-- ALTER TABLE agents ADD COLUMN created_by_user_id BIGINT NULL;
-- ALTER TABLE prompts ADD COLUMN created_by_user_id BIGINT NULL;
-- ALTER TABLE tools ADD COLUMN created_by_user_id BIGINT NULL;
-- ALTER TABLE knowledge_bases ADD COLUMN created_by_user_id BIGINT NULL;
-- ALTER TABLE documents ADD COLUMN uploaded_by_user_id BIGINT NULL;
-- -- 回填：UPDATE agents a JOIN users u ON a.created_by = u.username
-- --         SET a.created_by_user_id = u.id;
-- -- 之后加 NOT NULL + FK，最后弃旧列

-- OLAP 汇总表（刻意反范式，仅当 conversations+messages 聚合实测过慢才上）：
-- CREATE TABLE daily_agent_stats (
--     agent_id BIGINT NOT NULL, day DATE NOT NULL,
--     calls INT NOT NULL DEFAULT 0, tokens BIGINT NOT NULL DEFAULT 0,
--     cost NUMERIC(12,4) NOT NULL DEFAULT 0,
--     success_count INT NOT NULL DEFAULT 0, failed_count INT NOT NULL DEFAULT 0,
--     avg_duration_ms INT NOT NULL DEFAULT 0, avg_satisfaction NUMERIC(3,2) NULL,
--     PRIMARY KEY (agent_id, day)
-- );
-- CREATE TABLE daily_model_cost (
--     model_id BIGINT NOT NULL, day DATE NOT NULL,
--     calls INT NOT NULL DEFAULT 0,
--     input_tokens BIGINT NOT NULL DEFAULT 0, output_tokens BIGINT NOT NULL DEFAULT 0,
--     cost NUMERIC(12,4) NOT NULL DEFAULT 0,
--     PRIMARY KEY (model_id, day)
-- );
