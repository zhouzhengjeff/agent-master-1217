# 融创 Agent 平台

领域模型与术语表。所有术语以此文件为准；发现冲突随时修正。

## 语言

**Agent**：
平台托管的智能体实例。具备版本、配置、绑定模型/Prompt/工具/知识库、状态（启停）、统计指标。
_Avoid_：assistant、bot、智能体

**AgentVersion**：
Agent 的一次发布快照。含版本号（语义化字符串）、配置 JSON、变更说明、发布人/时间、是否当前版本。
_Avoid_：agent_version、快照

**AgentConfig**：
Agent 的完整运行时配置，JSON 存储。结构见 `AgentConfigSchema`：`model`、`prompt`、`rag`、`tools`、`advanced`。
_Avoid_：配置、settings

**Prompt**：
可复用的提示词模板。含名称、分类、标签、内容、变量定义、版本管理、发布状态。
_Avoid_：prompt_template、模板

**PromptVersion**：
Prompt 的一次发布快照。含版本号、内容快照、变更说明、发布人/时间、是否当前版本。
_Avoid_：prompt_version、版本

**ModelProvider**：
大模型供应商。含名称、类型（openai/anthropic/aliyun/azure/local/custom）、端点、API Key（需加密）、连接状态。
_Avoid_：provider、供应商

**LLMModel**：
供应商下的具体模型。含显示名、标识符（如 `gpt-4`）、能力标签、上下文长度、状态、价格、是否默认。
_Avoid_：model、模型

**KnowledgeBase**：
知识库。含名称、描述、嵌入模型、分段策略、检索策略、状态、文档/分段计数。
_Avoid_：kb、知识库实例

**Document**：
上传到知识库的原始文件。含文件名、类型、大小、MinIO 路径、处理状态、分段计数、字数、错误信息、上传人/时间。
_Avoid_：doc、文档

**Segment**：
文档的分段片段。含内容、位置序号、字数、Token 数、检索命中计数。隶属 Document 与 KnowledgeBase。
_Avoid_：chunk、分片、片段

**Tool**：
可被 Agent 调用的工具。含名称、类型（builtin/http_api/custom_function）、配置、Function Calling 定义、启用状态、统计指标。
_Avoid_：function、工具定义

**User**：
平台用户。含用户名、邮箱、密码哈希、启用标志、超管标志、最后登录时间、角色集合。
_Avoid_：account、账号

**Role**：
角色。含编码、名称、描述、权限集合。
_Avoid_：角色定义

**Permission**：
权限。含编码（格式 `模块:操作` 或 `模块:子资源:操作`）、名称、描述。权限集合决定接口访问。
_Avoid_：perm、权限点

**UserRole**：
用户-角色关联表（复合主键）。无业务字段。
_Avoid_：user_roles

**RolePermission**：
角色-权限关联表（复合主键）。无业务字段。
_Avoid_：role_permissions

**Conversation**：
一次完整的对话会话。含所属 Agent、用户、消息轮数、状态、Token 消耗、耗时、满意度、开始时间。后端暂未实现，仅前端 Mock。
_Avoid_：session、会话

**Message**：
对话中的单条消息。含角色（user/assistant/tool）、内容、Token 计数、工具调用详情、耗时。后端暂未实现。
_Avoid_：msg、消息

**ApiKey**：
系统级 API 密钥。含名称、脱敏密钥、作用域、状态、创建/最后使用/过期/吊销时间。后端暂未实现。
_Avoid_：api_key、密钥

**AuditLog**：
操作审计记录。含操作者、动作、目标资源、前后值、IP、时间、结果。后端暂未实现。
_Avoid_：audit、审计

**Alert**：
系统告警。含规则、严重级、消息、状态、触发/确认/恢复时间、接收人。后端暂未实现。
_Avoid_：alarm、告警

**SystemSetting**：
系统级全局配置键值。后端暂未实现（目前配置在 `.env`）。
_Avoid_：settings、配置

**UserPreference**：
当前登录用户的个人偏好。后端暂未实现（前端 `/settings` 页面）。
_Avoid_：preference、偏好

---

## 状态机（按实体）

**AgentStatus**：
`draft` → `active` / `inactive` / `error`
发布后置为 `inactive`（需手动启动）。

**ToolStatus**：
`disabled` → `enabled` / `error`
启停由 `tool:enable` 权限控制。

**DocumentStatus**：
`pending` → `processing` → `completed` / `failed`
失败可 `retry`。

**KnowledgeBaseStatus**：
`empty` → `ready` / `indexing` / `error`

**ProviderStatus**：
`disconnected` → `connected` / `error`

**ModelStatus**：
`available` / `unavailable` / `rate_limited`

**PromptStatus**：
`draft` / `published`

**ApiKeyStatus**：
`active` / `expired` / `revoked`

---

## 关系基数

- User M:N Role（经 UserRole）
- Role M:N Permission（经 RolePermission）
- ModelProvider 1:N LLMModel（provider_id）
- Prompt 1:N PromptVersion（prompt_id）
- Agent 1:N AgentVersion（agent_id）
- KnowledgeBase 1:N Document（kb_id）
- Document 1:N Segment（doc_id）
- KnowledgeBase 1:N Segment（kb_id，冗余外键，便于直接按库查分段）

---

## 关键决策（需 ADR）

1. **api_key 加密存储** — 当前明文，需引入 Fernet/AES-GCM，密钥走环境变量。
2. **retrieval_test 占位** — 当前返回 None，需实现或标记为异步任务。
3. **publish 后自动 inactive** — 体验反直觉，需确认是否改为保持原状态或新增 `auto_start` 配置。
4. **created_by 类型不一致** — service 签名 `str` 实传 `User`，需统一为用户名字符串并在 API 层转换。
5. **双方言兼容（SQLite/MySQL）** — JSON 列、BigInteger 自增、全文检索需双写验证。

---

## 待确认清单（高优先级）

- [ ] Agent 与 Prompt/Model/Tool/Knowledge 的具体关联基数与存储方式（JSON 字段 vs 关联表）
- [ ] Segment 是否存 embedding / 向量维度 / 向量存哪里（pgvector? 单独表? 同表 BLOB?）
- [ ] 软删除策略：是否所有表加 `deleted_at`？级联删除行为？
- [ ] 用户个人偏好与系统配置是否入库、存哪些键？
- [ ] Conversation/Message/ApiKey/AuditLog/Alert/SystemSetting 是否本期建表？
- [ ] operator 是否应有 `agent:delete` 权限？（当前 V3 裁定排除）
- [ ] viewer 是否可见 `system:user:list`？（当前 V3 裁定可见，可推翻）
