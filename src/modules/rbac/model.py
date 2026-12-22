"""RBAC 领域模型与常量：权限目录、预置角色、角色权限映射、演示账号。

本模块是权限编码与角色权限集在本仓库的**唯一来源**：
`init_data.py`（种子脚本）与 `test/conftest.py`（测试基建）都从这里 import，
任何地方不得再抄第二份字面量（overview-plan R-7：目录三处漂移是已知风险）。

编码规则：小写 `模块:操作`，允许冒号分层，禁止通配符 `*`。
清单逐字照 docs/design/plans/overview-plan.md §5（56 条）。
"""

# ==================== 权限目录（56 条） ====================

# 56 条 (code, name, description)；description 取与 name 同值（无额外文案，
# 见 permission-core-plan Task 1）。
PERMISSION_CATALOG: tuple[tuple[str, str, str], ...] = (
    # agent 模块（8 条）
    ("agent:read", "查看Agent", "查看Agent"),
    ("agent:create", "创建Agent", "创建Agent"),
    ("agent:update", "编辑Agent", "编辑Agent"),
    ("agent:delete", "删除Agent", "删除Agent"),
    ("agent:run", "启动/停止Agent", "启动/停止Agent"),
    ("agent:publish", "发布Agent版本", "发布Agent版本"),
    ("agent:version", "查看Agent版本历史", "查看Agent版本历史"),
    ("agent:rollback", "回滚Agent版本", "回滚Agent版本"),
    # model 模块（4 条）
    ("model:read", "查看模型", "查看模型"),
    ("model:create", "创建模型", "创建模型"),
    ("model:update", "编辑模型", "编辑模型"),
    ("model:delete", "删除模型", "删除模型"),
    # provider 模块（5 条）
    ("provider:read", "查看供应商", "查看供应商"),
    ("provider:create", "创建供应商", "创建供应商"),
    ("provider:update", "编辑供应商", "编辑供应商"),
    ("provider:delete", "删除供应商", "删除供应商"),
    ("provider:test", "测试供应商连接", "测试供应商连接"),
    # prompt 模块（6 条）
    ("prompt:read", "查看Prompt", "查看Prompt"),
    ("prompt:create", "创建Prompt", "创建Prompt"),
    ("prompt:update", "编辑Prompt", "编辑Prompt"),
    ("prompt:delete", "删除Prompt", "删除Prompt"),
    ("prompt:publish", "发布Prompt版本", "发布Prompt版本"),
    ("prompt:rollback", "回滚Prompt版本", "回滚Prompt版本"),
    # knowledge 模块（13 条）
    ("knowledge:read", "查看知识库", "查看知识库"),
    ("knowledge:create", "创建知识库", "创建知识库"),
    ("knowledge:update", "编辑知识库", "编辑知识库"),
    ("knowledge:delete", "删除知识库", "删除知识库"),
    ("knowledge:config", "编辑分段与检索配置", "编辑分段与检索配置"),
    ("knowledge:document:upload", "上传知识库文档", "上传知识库文档"),
    ("knowledge:document:read", "查看知识库文档", "查看知识库文档"),
    ("knowledge:document:delete", "删除知识库文档", "删除知识库文档"),
    ("knowledge:document:retry", "重试文档处理", "重试文档处理"),
    ("knowledge:segment:read", "查看知识库分段", "查看知识库分段"),
    ("knowledge:segment:update", "编辑知识库分段", "编辑知识库分段"),
    ("knowledge:segment:delete", "删除知识库分段", "删除知识库分段"),
    ("knowledge:retrieval-test", "知识库检索测试", "知识库检索测试"),
    # tool 模块（6 条）
    ("tool:read", "查看工具", "查看工具"),
    ("tool:create", "创建工具", "创建工具"),
    ("tool:update", "编辑工具", "编辑工具"),
    ("tool:delete", "删除工具", "删除工具"),
    ("tool:enable", "启用/禁用工具", "启用/禁用工具"),
    ("tool:test", "测试工具", "测试工具"),
    # system 模块（14 条）
    ("system:user:list", "查看用户", "查看用户"),
    ("system:user:create", "创建用户", "创建用户"),
    ("system:user:update", "编辑用户", "编辑用户"),
    ("system:user:delete", "删除用户", "删除用户"),
    ("system:user:assign-role", "给用户分配角色", "给用户分配角色"),
    ("system:role:list", "查看角色", "查看角色"),
    ("system:role:create", "创建角色", "创建角色"),
    ("system:role:update", "编辑角色", "编辑角色"),
    ("system:role:delete", "删除角色", "删除角色"),
    ("system:role:assign-permission", "给角色分配权限", "给角色分配权限"),
    ("system:permission:list", "查看权限", "查看权限"),
    ("system:permission:create", "创建权限", "创建权限"),
    ("system:permission:update", "编辑权限", "编辑权限"),
    ("system:permission:delete", "删除权限", "删除权限"),
)

# 全部权限编码集合（56 条，frozenset 天然去重）
ALL_PERMISSION_CODES: frozenset[str] = frozenset(
    code for code, _, _ in PERMISSION_CATALOG
)

# 模块前缀集合：{agent, model, provider, prompt, knowledge, tool, system}
PERMISSION_MODULES: frozenset[str] = frozenset(
    code.split(":")[0] for code in ALL_PERMISSION_CODES
)

# ==================== 预置角色（3 个） ====================

ROLE_DEFS: tuple[tuple[str, str, str], ...] = (
    ("admin", "管理员", "系统管理员,拥有全部权限"),
    ("operator", "运营人员", "日常业务操作人员"),
    ("viewer", "只读访客", "只有查看类权限"),
)

# operator（37 条）：业务模块全部非删除权限 + 系统三件套只读。
# 裁定 D-05：不含任何 `:delete` 编码（PRD 验收清单明确 operator 不可删除 Agent，
# 本文把这条统一规则推广到全部业务模块）。与 PROJECT_SPEC_V3 §5.7 的 44 条口径不同
# （那份只排除 agent:delete），以 overview-plan D-05 为准。
OPERATOR_PERMISSION_CODES: frozenset[str] = frozenset({
    # agent（7）：不含 agent:delete
    "agent:read", "agent:create", "agent:update", "agent:run",
    "agent:publish", "agent:version", "agent:rollback",
    # model（3）：不含 model:delete
    "model:read", "model:create", "model:update",
    # provider（4）：不含 provider:delete
    "provider:read", "provider:create", "provider:update", "provider:test",
    # prompt（5）：不含 prompt:delete
    "prompt:read", "prompt:create", "prompt:update", "prompt:publish", "prompt:rollback",
    # knowledge（10）：不含 knowledge:delete / document:delete / segment:delete
    "knowledge:read", "knowledge:create", "knowledge:update", "knowledge:config",
    "knowledge:document:upload", "knowledge:document:read", "knowledge:document:retry",
    "knowledge:segment:read", "knowledge:segment:update", "knowledge:retrieval-test",
    # tool（5）：不含 tool:delete
    "tool:read", "tool:create", "tool:update", "tool:enable", "tool:test",
    # system 只读（3）：不含 system 写权限与 assign-*
    "system:user:list", "system:role:list", "system:permission:list",
})

# viewer（12 条）：各模块读权限 + 系统三件套只读。
# overview §6 的表格把权限数标成 13、其下枚举实际只有 12 条（数量笔误），
# 以枚举出的编码集合与 PROJECT_SPEC_V3 §5.7 为准；含 knowledge:document:read
# （PRD V3 §12 第 11 条补授，否则 viewer 打开知识库详情的文档 Tab 会 403）。
VIEWER_PERMISSION_CODES: frozenset[str] = frozenset({
    "agent:read", "agent:version",
    "model:read",
    "provider:read",
    "prompt:read",
    "knowledge:read", "knowledge:document:read", "knowledge:segment:read",
    "tool:read",
    "system:user:list", "system:role:list", "system:permission:list",
})

# 角色 → 权限编码集合（viewer ⊂ operator ⊂ admin）
ROLE_PERMISSION_CODES: dict[str, frozenset[str]] = {
    "admin": ALL_PERMISSION_CODES,
    "operator": OPERATOR_PERMISSION_CODES,
    "viewer": VIEWER_PERMISSION_CODES,
}

# ==================== 演示账号 ====================

# (username, password, email, role_code, is_superuser)
DEMO_ACCOUNTS: tuple[tuple[str, str, str, str, bool], ...] = (
    ("admin", "123456", "admin@example.com", "admin", True),
    ("operator", "123456", "operator@example.com", "operator", False),
    ("viewer", "123456", "viewer@example.com", "viewer", False),
)
