// 权限目录镜像：与后端 src/modules/rbac/model.py 的 56 条逐字一致
// （权威来源：docs/design/plans/overview-plan.md §5；后端目录调整后需同步本文件）

export interface PermissionDef {
  code: string
  name: string
  description: string
}

export const PERMISSION_CATALOG: PermissionDef[] = [
  { code: 'agent:read', name: '查看Agent', description: '查看Agent' },
  { code: 'agent:create', name: '创建Agent', description: '创建Agent' },
  { code: 'agent:update', name: '编辑Agent', description: '编辑Agent' },
  { code: 'agent:delete', name: '删除Agent', description: '删除Agent' },
  { code: 'agent:run', name: '启动/停止Agent', description: '启动/停止Agent' },
  { code: 'agent:publish', name: '发布Agent版本', description: '发布Agent版本' },
  { code: 'agent:version', name: '查看Agent版本历史', description: '查看Agent版本历史' },
  { code: 'agent:rollback', name: '回滚Agent版本', description: '回滚Agent版本' },
  { code: 'model:read', name: '查看模型', description: '查看模型' },
  { code: 'model:create', name: '创建模型', description: '创建模型' },
  { code: 'model:update', name: '编辑模型', description: '编辑模型' },
  { code: 'model:delete', name: '删除模型', description: '删除模型' },
  { code: 'provider:read', name: '查看供应商', description: '查看供应商' },
  { code: 'provider:create', name: '创建供应商', description: '创建供应商' },
  { code: 'provider:update', name: '编辑供应商', description: '编辑供应商' },
  { code: 'provider:delete', name: '删除供应商', description: '删除供应商' },
  { code: 'provider:test', name: '测试供应商连接', description: '测试供应商连接' },
  { code: 'prompt:read', name: '查看Prompt', description: '查看Prompt' },
  { code: 'prompt:create', name: '创建Prompt', description: '创建Prompt' },
  { code: 'prompt:update', name: '编辑Prompt', description: '编辑Prompt' },
  { code: 'prompt:delete', name: '删除Prompt', description: '删除Prompt' },
  { code: 'prompt:publish', name: '发布Prompt版本', description: '发布Prompt版本' },
  { code: 'prompt:rollback', name: '回滚Prompt版本', description: '回滚Prompt版本' },
  { code: 'knowledge:read', name: '查看知识库', description: '查看知识库' },
  { code: 'knowledge:create', name: '创建知识库', description: '创建知识库' },
  { code: 'knowledge:update', name: '编辑知识库', description: '编辑知识库' },
  { code: 'knowledge:delete', name: '删除知识库', description: '删除知识库' },
  { code: 'knowledge:config', name: '编辑分段与检索配置', description: '编辑分段与检索配置' },
  { code: 'knowledge:document:upload', name: '上传知识库文档', description: '上传知识库文档' },
  { code: 'knowledge:document:read', name: '查看知识库文档', description: '查看知识库文档' },
  { code: 'knowledge:document:delete', name: '删除知识库文档', description: '删除知识库文档' },
  { code: 'knowledge:document:retry', name: '重试文档处理', description: '重试文档处理' },
  { code: 'knowledge:segment:read', name: '查看知识库分段', description: '查看知识库分段' },
  { code: 'knowledge:segment:update', name: '编辑知识库分段', description: '编辑知识库分段' },
  { code: 'knowledge:segment:delete', name: '删除知识库分段', description: '删除知识库分段' },
  { code: 'knowledge:retrieval-test', name: '知识库检索测试', description: '知识库检索测试' },
  { code: 'tool:read', name: '查看工具', description: '查看工具' },
  { code: 'tool:create', name: '创建工具', description: '创建工具' },
  { code: 'tool:update', name: '编辑工具', description: '编辑工具' },
  { code: 'tool:delete', name: '删除工具', description: '删除工具' },
  { code: 'tool:enable', name: '启用/禁用工具', description: '启用/禁用工具' },
  { code: 'tool:test', name: '测试工具', description: '测试工具' },
  { code: 'system:user:list', name: '查看用户', description: '查看用户' },
  { code: 'system:user:create', name: '创建用户', description: '创建用户' },
  { code: 'system:user:update', name: '编辑用户', description: '编辑用户' },
  { code: 'system:user:delete', name: '删除用户', description: '删除用户' },
  { code: 'system:user:assign-role', name: '给用户分配角色', description: '给用户分配角色' },
  { code: 'system:role:list', name: '查看角色', description: '查看角色' },
  { code: 'system:role:create', name: '创建角色', description: '创建角色' },
  { code: 'system:role:update', name: '编辑角色', description: '编辑角色' },
  { code: 'system:role:delete', name: '删除角色', description: '删除角色' },
  { code: 'system:role:assign-permission', name: '给角色分配权限', description: '给角色分配权限' },
  { code: 'system:permission:list', name: '查看权限', description: '查看权限' },
  { code: 'system:permission:create', name: '创建权限', description: '创建权限' },
  { code: 'system:permission:update', name: '编辑权限', description: '编辑权限' },
  { code: 'system:permission:delete', name: '删除权限', description: '删除权限' },
]

export const ALL_PERMISSION_CODES: string[] = PERMISSION_CATALOG.map((p) => p.code)
