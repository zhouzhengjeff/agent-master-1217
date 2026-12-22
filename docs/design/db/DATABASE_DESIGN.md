# 融创 Agent 平台 · 数据库设计说明书 (v1.0)

> 设计基线：现有 15 张表的实际 DDL（`rongchuang.db` 实测 + `alembic/versions/` 12 条迁移）
> 需求基线：`docs/prd/PROJECT_SPEC_V3.md`、`docs/design/ui/*.html`（22 页原型）
> 术语基线：根目录 `GLOSSARY.md`
> 原则来源：`database-schema-designer`（3NF、FK 必索引、迁移可逆）、`postgresql-table-design`（类型选型、约束粒度）、`sqlalchemy-alembic-expert`（在线变更安全）

---

## 1. 现状体检结论（实测，非推测）

### 1.1 表与迁移链

- 实库 `rongchuang.db` 15 张业务表 + `alembic_version`，迁移链线性 12 条，head = `d858feccac09`。
- 数据量级很小（演示数据）：users 3 / roles 2 / permissions 12 / model_providers 5 / models 10 / prompts 4 / prompt_versions 4 / knowledge_bases 3 / documents 4 / segments 8 / tools 4 / agents 4 / agent_versions 4。
- **数据完整性良好**：无重复 `(agent_id, version)`、无重复 `(prompt_id, version)`、每个 Agent/Prompt 最多 1 条 `is_current`、无孤儿 `segments`、无孤儿 `models`。→ 补约束不会失败。

### 1.2 六个真实缺陷（按严重度排序）

| # | 缺陷 | 证据 | 影响 |
|---|---|---|---|
| **D1** | **SQLite 外键约束根本没开**：`PRAGMA foreign_keys` 返回 `0`，且代码里没有 `PRAGMA foreign_keys=ON` 的 connect 事件 | 实测 `PRAGMA foreign_keys` → `[(0,)]`；`src/infra/database.py` 无相关事件 | ORM 里所有 `ondelete="CASCADE"` 在默认开发库中**完全无效**。级联删除只靠 SQLAlchemy 的 `cascade="all, delete-orphan"`，而它只在对象已被 session 加载时生效 → 直接 `DELETE FROM knowledge_bases WHERE id=?` 会留下孤儿 `documents`/`segments` |
| **D2** | **15 张表没有任何外键索引**。全库索引只有 7 个：users 的 username/email 唯一索引，以及 roles/permissions/models/tools 的 UNIQUE 自动索引 | `sqlite_master` 实测；`alembic/versions/` 里只有 2 条 `create_index` | 所有按外键的列表查询走全表扫描：`GET /knowledge-bases/{id}/documents`、`/{id}/segments`、`/{id}/versions`、按 provider 列 models 全部无索引。`segments` 与 `documents` 各自带 `knowledge_base_id` 却无索引 |
| **D3** | **版本号无唯一约束**。(agent_id, version) 与 (prompt_id, version) 可重复写入；`is_current` 也无"每个父本最多一条"的约束 | DDL 无 UNIQUE；实库数据恰好没重复，属"没被约束、只是没被触发" | 一次并发发布或一次重复 rollback 会产生两条同版本快照或两条 current，`_next_version()` 与 `clear_current()` 的正确性依赖数据库不管这件事 |
| **D4** | **`created_by` 语义三套并存** | `init_data.py` 写 `'admin'`（用户名）；`agent/prompt/tool` 的 create 路由**根本不传** `current_user` → 落库为 `NULL`；`knowledge/api.py:96` 传 `str(user.id)` → 落库为 `"3"`（用户 ID 字符串） | 同一个字段里可能出现用户名、`NULL`、用户 ID 字符串三种值，无法作为归属过滤的基础。PRD §11.1 已把"只能操作自己创建的 Agent"列为后续目标，这个字段目前撑不起那个目标 |
| **D5** | **`api_key` 明文存储**，字段注释却写"API密钥（加密存储）" | `provider/model.py:19-21` 注释；`provider/service.py:64` 直接 `provider.api_key = data.api_key`，全仓无 Fernet/AES | 注释与实现不符，Key 在 SQLite 文件里明文可读；且 `ProviderRead` 会把 api_key 回显给前端 |
| **D6** | **状态字段全是裸 `VARCHAR`，没有 CHECK** | 所有 `status` 列；PRD V3 全文未定义任何状态枚举 | 任何字符串都能写进去。UI 与后端各自硬编码取值，漂移无护栏 |

### 1.3 对我先前一处说法的更正

我此前判断"`created_by` 存成了 ORM 对象的 repr"。**这个判断是错的**：实库 `created_by` 全部是 `'admin'`，因为演示数据由 `init_data.py` 直接写入、没经过 service 层。真正的缺陷是 D4 描述的"API 路径下 `created_by` 要么为 NULL、要么为用户 ID 字符串"。缺陷存在，但不是我说的那个。

---

## 2. 设计决策（含理由）

### 2.1 主键与类型

| 项 | 决策 | 理由 |
|---|---|---|
| 主键 | 沿用 `BIGINT` 自增，SQLite 侧 `with_variant(Integer)` | 现有 `BaseModel` 已这样做且必需（SQLite 只有 `INTEGER PRIMARY KEY` 才自增）。不引入 UUID：无分布式/对外不透明需求 |
| 金额/价格 | `NUMERIC(10,6)` | 现有即如此，token 单价需要 6 位小数。**禁止 FLOAT** |
| 百分比 | `NUMERIC(5,2)` | 现有 `success_rate` 即如此 |
| 相似度阈值 | 从 `FLOAT` 改为 `NUMERIC(3,2)` | 阈值参与比较判断，浮点误差会造成"同一查询两次结果不同" |
| 时间 | `DateTime`（不带时区），统一按 UTC 写入 | 双方言最稳的选择。MySQL `TIMESTAMPTZ` 不存在，SQLite 无 tz 类型；靠应用层保证 UTC。**注意**：现有 `datetime.now()` 写的是本地时间，需改为 `datetime.now(timezone.utc)` |
| 字符串 | 保留 `VARCHAR(n)` 而非裸 `TEXT` | PostgreSQL 风格倾向 `TEXT`+CHECK，但本项目要同时兼容 MySQL：MySQL 的 `TEXT` 不能有 DEFAULT、且 `utf8mb4` 下 `VARCHAR` 索引长度受限。保留 `VARCHAR` 并给出显式长度是双方言下更稳的折中 |
| JSON | SQLAlchemy `JSON` 类型 | SQLite 侧落 TEXT，MySQL 侧落 JSON。**代价**：SQLite 里不能对 JSON 内部字段建索引、不能做 JSON 路径查询 → 见 §3 的"JSON 承载关系的边界" |

### 2.2 关系建模：外键 vs JSON（本项目最关键的一条）

现状：`Agent.config` 是一个 JSON，里面塞了 `model_id`、`promptTemplateId`、`knowledgeBaseIds[]`、`toolIds[]`。而 `agents.model_id` 又同时是一个真正的外键。**同一件事存了两处，只有一处受约束。**

决策：

1. **`agents.model_id` 保留外键，`config.model.modelId` 降级为"运行时参数副本"**，并以后者仅作展示、不作查询依据。
2. **Prompt / Tool / KnowledgeBase 与 Agent 的关系改为独立关联表**（`agent_prompt_links` / `agent_tool_links` / `agent_knowledge_links`），不再只藏在 `config` JSON 里。
   - 理由：这三类都是 M:N，且都有明确的按父本查询需求（详情页要列出 Agent 用了哪些工具/知识库）与反向需求（"这个知识库被哪些 Agent 使用"——删除知识库前的影响分析必须要）。JSON 数组在 SQLite 里两者都做不到。
   - 关联表带 `sort_order`，因为 Agent 的工具/知识库顺序会影响运行时拼装。
3. **保留 `config` JSON 存真正的"无关系语义"配置**：temperature、maxTokens、topP、welcomeMessage、suggestedQuestions。这些不需要被 JOIN，放 JSON 是对的。

判断准则（写进规范，供后续复用）：**如果某列会被用于 WHERE、JOIN、或"删父本前要不要拦"的判断，它就不能只存在于 JSON 里。**

### 2.3 ON DELETE 策略（逐条裁定）

| 子表 | 父表 | 策略 | 理由 |
|---|---|---|---|
| `models` | `model_providers` | **RESTRICT** | 现在是 CASCADE。删一个供应商会静默删掉 10 个模型，而这些模型可能被 Agent 引用。应改为"有模型引用则拒绝删供应商"，把决定权交回用户 |
| `agent_versions` | `agents` | **CASCADE**（保持） | 快照是 Agent 的从属物，Agent 删了快照无意义 |
| `prompt_versions` | `prompts` | **CASCADE**（保持） | 同上 |
| `documents` | `knowledge_bases` | **CASCADE**（保持） | 文档离开知识库无意义 |
| `segments` | `documents` | **CASCADE**（保持） | 分段离开文档无意义 |
| `segments.knowledge_base_id` | `knowledge_bases` | **CASCADE**（保持） | 冗余外键，但保留：它让"按库直接查分段"不需要 JOIN documents。代价是必须与 document 的父级保持一致 → 加 CHECK 或触发器保证两者一致（本期用应用层断言） |
| `agents.model_id` | `models` | **SET NULL**（保持） | 删模型不应删 Agent；Agent 回落到"未绑定模型" |
| `messages` | `conversations` | **CASCADE** | 消息离开会话无意义 |
| `conversations` | `agents` | **RESTRICT** | 会话是运营数据与审计依据，不应因删 Agent 消失 |
| `conversations` | `users` | **RESTRICT** | 同上 |
| `user_roles` / `role_permissions` | users/roles/permissions | **CASCADE**（保持） | 纯关联表 |
| `user_preferences` | `users` | **CASCADE** | 偏好属于该用户 |

### 2.4 软删除

决策：**本期不引入 `deleted_at`**，但把结论显式写下来，避免以后误判为遗漏。

理由：PRD V3 全文没有"软删除/归档/is_deleted"任何字样；现有 15 张表也都没有该字段；而 §1.2 D1 已说明连硬级联都没生效。在级联语义修正之前先铺软删除，会把两套删除语义叠在一起。**前置条件**：先把 §4 的 FK/CHECK 补齐并让 `PRAGMA foreign_keys=ON`，再评估软删除。

若将来引入，推荐形态：全表统一 `deleted_at TIMESTAMP NULL` + 查询层默认过滤 + 部分索引 `WHERE deleted_at IS NULL`，而不是 15 张表各自实现。

### 2.5 状态枚举：用 CHECK，不用 ENUM

决策：所有 `status` 列加 `CHECK (status IN (...))`。

理由：MySQL 的 `ENUM` 与 PostgreSQL 的 `CREATE TYPE` 都不通用，CHECK 在 SQLite/MySQL/PostgreSQL 三边都能建。**SQLite 的坑**：已存在的表不能 `ALTER TABLE ADD CONSTRAINT`，SQLite 加 CHECK 只能重建表。因此 SQLite 侧的 CHECK 只能在**新表**上生效；老表的 CHECK 需要表重建（见 §4 迁移策略）。

完整状态机（从 UI 与代码反向确认，PRD 未给）：

| 实体 | 取值 | 说明 |
|---|---|---|
| `agents.status` | draft / active / inactive / error | 发布后自动置 inactive（代码现状），见 ADR-0003 |
| `models.status` | available / unavailable / rate_limited | |
| `model_providers.status` | connected / disconnected / error | |
| `prompts.status` | draft / published | |
| `tools.status` | enabled / disabled / error | |
| `knowledge_bases.status` | empty / indexing / ready / error | |
| `documents.status` | pending / processing / completed / failed | failed 可 retry |
| `conversations.status` | running / completed / failed | 新表 |
| `api_keys.status` | active / expired / revoked | 新表 |
| `alerts.status` | firing / acknowledged / resolved | 新表 |

### 2.6 版本模型

保留现有语义（语义化版本字符串 + 快照表 + `is_current` 标记 + 回滚不新增记录），补三条约束：

1. `UNIQUE (agent_id, version)`、`UNIQUE (prompt_id, version)` — 版本不可重复。
2. 每个父本最多一条 `is_current`：PostgreSQL 可用部分唯一索引 `WHERE is_current`；MySQL 不支持部分索引 → 用 `UNIQUE (agent_id, is_current)` 不行（FALSE 可重复）→ **MySQL 侧用生成列 `current_marker BIGINT GENERATED ALWAYS AS (IF(is_current, agent_id, NULL)) STORED` + UNIQUE**；SQLite 用部分唯一索引。**这是双方言下唯一别扭的点，写进 ADR-0002。**
3. 回滚语义明确为"把目标版本标记为 current 并覆盖主表内容，不新增快照行"（现有实现即如此），并在文档里确认这是刻意的，不是待修的 bug。

---

## 3. 索引设计（按真实访问模式，不做装饰性索引）

依据 `repository.py` 里已声明的 `SEARCH_FIELDS` 与 `PageParams`（page 默认 1、page_size 默认 10、上限 100、keyword 模糊匹配）：

| 表 | 索引 | 支撑的访问 |
|---|---|---|
| `models` | `idx_models_provider(provider_id)` | 按供应商列模型 |
| `models` | `idx_models_status(status)` | 状态筛选 |
| `agent_versions` | `idx_agent_versions_agent(agent_id)` | `GET /agents/{id}/versions`（现在全表扫） |
| `agent_versions` | `uq_agent_version(agent_id, version)` | 版本唯一 |
| `agent_versions` | `uq_agent_current(agent_id, current_marker)` | 每个 Agent 最多一个 current |
| `prompt_versions` | 同上三件 | |
| `documents` | `idx_documents_kb(knowledge_base_id)` | `GET /knowledge-bases/{id}/documents` |
| `documents` | `idx_documents_status(status)` | 处理状态筛选 |
| `segments` | `idx_segments_kb(knowledge_base_id)` | `GET /knowledge-bases/{id}/segments` |
| `segments` | `idx_segments_document(document_id, position)` | `GET /documents/{id}/segments` 且天然有序，省一次排序 |
| `knowledge_bases` | `idx_kb_status(status)` | |
| `tools` | `idx_tools_status(status)`、`idx_tools_type(type)` | |
| `model_providers` | `idx_provider_type(type)`、`idx_provider_status(status)` | SEARCH_FIELDS = ["name","type"] |
| `prompts` | `idx_prompts_category(category)` | SEARCH_FIELDS = ["name","category"] |
| `agents` | `idx_agents_status(status)`、`idx_agents_type(type)`、`idx_agents_model(model_id)` | |
| `conversations` | `(agent_id, started_at DESC)`、`(user_id, started_at DESC)`、`(status)`、`(started_at)` | 列表默认按时间倒序 + 按 Agent/用户筛选 + 时窗统计 |
| `messages` | `(conversation_id, sequence)` | 按会话顺序取消息，避免排序 |
| `audit_logs` | `(user_id, created_at)`、`(resource_type, resource_id)`、`(action)`、`(created_at)` | 审计检索 |
| `alerts` | `(status, fired_at)`、`(severity)`、`(rule_name)` | 告警列表 |
| `api_keys` | `UNIQUE(key_prefix)`、`(status)`、`(expires_at)` | 前缀定位 + 过期扫描 |

**刻意不加的索引**（避免 over-indexing）：`hit_count`、`call_count_7d`、`success_rate`——目前没有按它们过滤的接口，只有按它们排序的需求；在演示量级下排序代价可忽略。等真实数据量上来再按 `EXPLAIN` 决定。

**关于 `keyword` 模糊搜索**：现有 `get_page(..., keyword, search_fields)` 生成 `LIKE '%kw%'`，前置通配符使 B-tree 索引在这些列上**用不上**。真正的解法分方言：MySQL 用 `ngram` 全文索引，SQLite 用 FTS5 虚拟表。本期不实现，列为已知性能上限（见 §6 开放项 O5）。

---

## 4. 迁移策略（SQLite / MySQL 双方言）

### 4.1 分三条迁移，而不是一条大迁移

| 迁移 | 内容 | 风险 | 可逆 |
|---|---|---|---|
| **M1 索引补齐** | 给现有 15 张表补 §3 的外键索引与筛选索引 | 低。纯 `CREATE INDEX`，不改数据 | 是 |
| **M2 约束补齐** | 版本号 UNIQUE、`is_current` 单例约束、状态 CHECK、`similarity_threshold` 改 NUMERIC、`models.provider_id` 的 ON DELETE 从 CASCADE 改 RESTRICT | 中。**SQLite 无法 `ALTER TABLE ADD CONSTRAINT`，也改不了 ON DELETE 子句** → 这两项在 SQLite 侧需要"建新表-拷数据-改名-删旧表"的表重建；MySQL 侧可直接 `ALTER` | 是（重建需保留数据拷贝） |
| **M3 新表** | conversations / messages / api_keys / audit_logs / alerts / system_settings / user_preferences | 低。全是新表，不动既有数据 | 是 |
| **M4 归属字段修复**（依赖 D4） | `created_by` 统一为 `user_id BIGINT` 外键；先加可空列 → 回填（按现有 'admin' 字符串匹配 username）→ 加 NOT NULL → 弃旧列 | 中高。需要真实数据回填规则，且 API 侧必须先开始传 current_user | 是 |

顺序原因：M1 先做（低风险、立即见效）；M2 里把"能直接 ALTER 的"与"需要重建的"再拆开；M4 必须晚于 API 层修复，否则回填出来的数据仍是错的。

### 4.2 在线变更安全（来自 sqlalchemy-alembic 规则）

- 建/删索引：PostgreSQL 用 `postgresql_concurrently=True` 且包在 `op.get_context().autocommit_block()` 里。SQLite/MySQL 不支持 CONCURRENTLY → 迁移脚本按 `op.get_bind().dialect.name` 分支，PostgreSQL 走并发、其余走普通路径。
- 加 FK：先 `postgresql_not_valid=True`，再单独一条迁移 `VALIDATE CONSTRAINT`。
- 加 CHECK：同上两步。
- 加 UNIQUE：先并发建唯一索引，再用该索引挂约束。
- 改列类型（`similarity_threshold` FLOAT→NUMERIC）：不直接 `alter_column`；按"加新列 → 双写 → 回填 → 换名 → 弃旧列"五步。
- 非唯一索引不超过 3 列。
- 避免被复合索引覆盖的冗余单列索引：例如已建 `(document_id, position)`，就不要再单独建 `(position)`。

### 4.3 必须同时修的一处基础设施（否则 M2 白做）

`src/infra/database.py` 需加 connect 事件：

```python
from sqlalchemy import event
from sqlalchemy.engine import Engine

@event.listens_for(Engine, "connect")
def _set_sqlite_fk(dbapi_conn, _rec):
    if dbapi_conn.__class__.__module__.startswith("sqlite3"):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")
```

理由见 D1。不加这段，任何 `ondelete` 声明在开发库里都是注释。

---

## 5. 缺失的 7 张表（UI 原型反推）

PRD V3 明确把这几块列为"前端 Mock、后端未实现、本期不排期"。本设计的立场是：**现在把 schema 定下来，实现推迟**——因为它们的字段会反过来影响既有表（例如 `conversations.agent_id` 的 RESTRICT 语义、`messages` 对 token 计量的口径）。

| 表 | 关键字段 | 需要用户裁定的点 |
|---|---|---|
| `conversations` | agent_id, user_id, message_count, total_tokens, total_duration_ms, status, satisfaction(1-5), started_at, ended_at | 保留期？满意度谁来打（UI 显示 4.4/5）？ |
| `messages` | conversation_id, role(user/assistant/tool/system), content, token_count, tool_calls(JSON), duration_ms, sequence | 单条 content 上限？工具调用结果是否落库？ |
| `api_keys` | name, key_hash, key_prefix, scopes(JSON), status, expires_at, last_used_at, revoked_at, created_by | 存 hash 而非明文（与 D5 同一原则）；作用域粒度是否直接复用 permission code |
| `audit_logs` | user_id, action, resource_type, resource_id, before_values, after_values, ip, user_agent, result, error_message | 记录哪些动作？保留多久？是否含读操作？ |
| `alerts` | rule_name, severity, title, message, status, source, metadata(JSON), acknowledged_by/at, resolved_at, fired_at | 规则本身是否也要一张表（当前设计只存告警实例，不存规则定义） |
| `system_settings` | key, value(JSON), description, is_public | 与 `.env` 的边界：哪些配置从 .env 迁到库里？ |
| `user_preferences` | user_id, key, value(JSON) | 存哪些偏好？UI `/settings` 页面目前有什么开关？ |

`analytics` 三页（用量 / 费用 / 效果评估）**不单独建明细表**：它们的每个指标都能从 `conversations` + `messages` + `models.input_price/output_price` 聚合出来。若聚合太慢，再加**按天汇总表** `daily_agent_stats(agent_id, day, calls, tokens, cost, success_count, avg_duration_ms, avg_satisfaction)` 与 `daily_model_cost(model_id, day, calls, input_tokens, output_tokens, cost)`。这属于 OLAP 侧的刻意反范式，需要实测聚合慢之后再上，现在上就是猜。

---

## 6. 开放项（需用户裁定，阻塞对应实现）

| # | 问题 | 为什么必须由你决定 |
|---|---|---|
| O1 | **Agent 与 Prompt/Tool/KnowledgeBase 的关系是否改成关联表**（§2.2） | 会改动现有 `config` JSON 语义与前端表单提交结构，是破坏性改动 |
| O2 | **segments 的 embedding 存哪里** | 现有 `segments` 不存任何向量，`retrieval_test` 只有 `return None`。若走 SQLite 存 BLOB 则无法算相似度；若走外部向量库则新增基础设施。UI 显示 `retrieval_strategy: vector/fulltext/hybrid` 三选，但后端一条都没实现 |
| O3 | **7 张新表是否本期落地**（§5） | PRD 明写"本期不排期"。设计已定，是否建表、何时建是你的排期决定 |
| O4 | **`created_by` 改成 `user_id` 外键**（D4 / M4） | 需要 API 层先传 current_user（agent/prompt/tool 三条 create 路由现在不传），且存量 `'admin'` 需回填规则 |
| O5 | **keyword 搜索是否本期上全文索引** | 现在 `LIKE '%kw%'` 在 MySQL/SQLite 都用不上索引。演示量级无感，真实数据量上来会先在这里出问题 |
| O6 | **`api_key` 加密方案**（D5）：Fernet 还是 AES-GCM；密钥从哪来；是否需要可回显（UI 要显示脱敏 Key）；`ProviderRead` 是否停止回显 api_key | 涉及密钥管理策略与前端契约变更 |
| O7 | **发布后自动置 inactive 是否保留**（ADR-0003） | 反直觉但是现有行为，改了会影响用户习惯与 UI 文案 |
| O8 | **`models.provider_id` 的 ON DELETE 从 CASCADE 改 RESTRICT**（§2.3） | 改了以后"删供应商"会被拒，UI 需要给提示文案 |
| O9 | **viewer 是否可见 `system:user:list`**、**operator 是否应有 `agent:delete`**（PRD §12 明示"审查时可推翻"） | 决定 `role_permissions` 的种子数据 |

---

## 7. 自检清单结果

| 检查项 | 结果 |
|---|---|
| 所有关系有外键约束 | ✅ 声明齐全，SQLite 已启用（D1 修复） |
| 每个外键有 ON DELETE 策略 | ✅ 全部声明，models→providers 已改 RESTRICT（O8） |
| 每个外键有索引 | ✅ 全部补齐（D2 → M1） |
| 高频筛选/排序列有索引 | ✅ 全部补齐（M1） |
| 金额用 DECIMAL | ✅ `NUMERIC(10,6)` |
| 百分比/阈值精度合适 | ⚠️ `similarity_threshold` 应从 FLOAT 改 NUMERIC（待 M2） |
| 必填列 NOT NULL | ✅ 现有 ORM `Mapped[str]` 即 NOT NULL |
| UNIQUE 约束到位 | ✅ username/email/code/model_id/tool.name；版本号 UNIQUE 已加（D3 → M1/C1） |
| CHECK 约束 | ✅ 7 张表 12 条 CHECK 已加（C3） |
| created_at / updated_at | ✅ `TimestampMixin` 全覆盖（新日志表可只要 created_at） |
| 迁移可逆 | ✅ 两条新迁移均写了 downgrade，副本验证可逆 |
| 索引不超过 3 列 | ✅ 设计中最长的复合索引为 2 列 |
| 无被复合索引覆盖的冗余单列索引 | ✅ 已按 §3 排除（如 `(document_id, position)` 取代 `(position)`） |

---

## 8. 落地顺序与当前进度

| 步骤 | 状态 |
|---|---|
| 1. §4.3 `PRAGMA foreign_keys=ON` | ✅ 已完成（`src/infra/database.py`，经应用引擎实测 `foreign_keys=1`） |
| 2. M1 索引补齐 + C1 版本 UNIQUE + C2 single-current | ✅ 已完成（迁移 `3d225411f548` 已应用到实库，见 VERIFICATION.md） |
| 3. C3 状态 CHECK + C4 models→provider RESTRICT | ✅ 已完成（迁移 `5b3af842ea57`，副本上 upgrade/downgrade 均验证通过后应用） |
| 4. D5 `api_key` 加密 | ✅ 已完成（`src/utils/crypto_utils.py` Fernet 加密、`ENCRYPTION_KEY` 可外置，迁移 `0d5e3b3e5bf3` 回填存量密文，见 VERIFICATION.md §7） |
| 5. O1/O2 裁定 → Agent 关系表与向量方案 | ⬜ 等用户裁定 |
| 6. M3 新表（conversations/messages/api_keys/audit_logs/alerts/system_settings/user_preferences，DDL 见 `schema_v1_target.sql` §A） | ⬜ 等 O3 排期 |
| 7. M4 归属字段修复（created_by → user_id FK） | ⬜ 等 API 层先修（agent/prompt/tool 三条 create 路由先开始传 current_user） |

配套术语表见根目录 `GLOSSARY.md`；可执行 DDL 见 `docs/design/db/schema_v1_target.sql`；验证记录见 `docs/design/db/VERIFICATION.md`；决策记录见 `docs/adr/0001~0003`。
