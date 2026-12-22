import type { User, Role, ApiKey, AuditLog, SystemAlert, SystemSettings } from '../../types/system';
import { ALL_PERMISSION_CODES, PERMISSION_CATALOG } from '@/config/permissions-catalog';

// mock 角色的权限集直接由 56 条目录派生（overview-plan §5.4 禁止通配符、R-7 防目录漂移），
// 语义与后端 src/modules/rbac/model.py 的 admin(56) / operator(37) / viewer(12) 对齐
const BUSINESS_MODULES = ['agent', 'model', 'provider', 'prompt', 'knowledge', 'tool'];
const moduleOf = (code: string) => code.split(':')[0];

// 开发者：业务模块的非删除权限（不含任何 :delete）
const developerPermissions = ALL_PERMISSION_CODES.filter(
  (code) => BUSINESS_MODULES.includes(moduleOf(code)) && !code.endsWith(':delete'),
);
// 运营人员：开发者权限 + 系统三件套只读
const operatorPermissions = [
  ...developerPermissions,
  'system:user:list',
  'system:role:list',
  'system:permission:list',
];
// 只读访客：各模块读权限 + Agent 版本历史 + 系统三件套只读
const viewerPermissions = ALL_PERMISSION_CODES.filter(
  (code) => code === 'agent:version' || code.endsWith(':read') || code.endsWith(':list'),
);

// 用户Mock数据
export const mockUsers: User[] = [
  {
    id: 'user-001',
    username: 'admin',
    email: 'admin@example.com',
    name: '系统管理员',
    avatar: 'https://api.dicebear.com/7.x/avataaars/svg?seed=admin',
    role: 'admin',
    status: 'active',
    department: '技术部',
    lastLoginAt: '2024-02-07T10:30:00Z',
    createdAt: '2024-01-01T00:00:00Z',
  },
  {
    id: 'user-002',
    username: 'zhangsan',
    email: 'zhangsan@example.com',
    name: '张三',
    avatar: 'https://api.dicebear.com/7.x/avataaars/svg?seed=zhangsan',
    role: 'developer',
    status: 'active',
    department: '研发部',
    lastLoginAt: '2024-02-07T09:15:00Z',
    createdAt: '2024-01-10T08:00:00Z',
  },
  {
    id: 'user-003',
    username: 'lisi',
    email: 'lisi@example.com',
    name: '李四',
    avatar: 'https://api.dicebear.com/7.x/avataaars/svg?seed=lisi',
    role: 'operator',
    status: 'active',
    department: '运营部',
    lastLoginAt: '2024-02-06T16:45:00Z',
    createdAt: '2024-01-15T10:30:00Z',
  },
  {
    id: 'user-004',
    username: 'wangwu',
    email: 'wangwu@example.com',
    name: '王五',
    avatar: 'https://api.dicebear.com/7.x/avataaars/svg?seed=wangwu',
    role: 'viewer',
    status: 'active',
    department: '产品部',
    lastLoginAt: '2024-02-07T08:20:00Z',
    createdAt: '2024-01-20T14:00:00Z',
  },
  {
    id: 'user-005',
    username: 'zhaoliu',
    email: 'zhaoliu@example.com',
    name: '赵六',
    avatar: 'https://api.dicebear.com/7.x/avataaars/svg?seed=zhaoliu',
    role: 'developer',
    status: 'inactive',
    department: '研发部',
    lastLoginAt: '2024-01-25T11:30:00Z',
    createdAt: '2024-01-12T09:00:00Z',
  },
];

// 角色Mock数据
export const mockRoles: Role[] = [
  {
    id: 'role-001',
    name: 'admin',
    displayName: '系统管理员',
    description: '拥有系统所有权限',
    permissions: ALL_PERMISSION_CODES,
    userCount: 1,
    createdAt: '2024-01-01T00:00:00Z',
    updatedAt: '2024-01-01T00:00:00Z',
  },
  {
    id: 'role-002',
    name: 'developer',
    displayName: '开发者',
    description: '可以创建和管理Agent、模型、工具等',
    permissions: developerPermissions,
    userCount: 5,
    createdAt: '2024-01-01T00:00:00Z',
    updatedAt: '2024-01-15T10:00:00Z',
  },
  {
    id: 'role-003',
    name: 'operator',
    displayName: '运营人员',
    description: '可以查看和使用Agent，管理知识库',
    permissions: operatorPermissions,
    userCount: 8,
    createdAt: '2024-01-01T00:00:00Z',
    updatedAt: '2024-01-20T14:30:00Z',
  },
  {
    id: 'role-004',
    name: 'viewer',
    displayName: '访客',
    description: '只能查看基本信息',
    permissions: viewerPermissions,
    userCount: 12,
    createdAt: '2024-01-01T00:00:00Z',
    updatedAt: '2024-01-01T00:00:00Z',
  },
];

// API密钥Mock数据
export const mockApiKeys: ApiKey[] = [
  {
    id: 'key-001',
    name: '生产环境密钥',
    key: 'sk-prod-*********************abc123',
    status: 'active',
    permissions: ['agent:use', 'conversation:read'],
    rateLimit: 1000,
    usageCount: 45678,
    lastUsedAt: '2024-02-07T10:30:00Z',
    expiresAt: '2025-02-07T00:00:00Z',
    createdAt: '2024-01-15T10:00:00Z',
    createdBy: 'user-001',
  },
  {
    id: 'key-002',
    name: '测试环境密钥',
    key: 'sk-test-*********************def456',
    status: 'active',
    permissions: ['*'],
    rateLimit: 100,
    usageCount: 8934,
    lastUsedAt: '2024-02-07T09:15:00Z',
    expiresAt: '2024-08-07T00:00:00Z',
    createdAt: '2024-01-20T14:30:00Z',
    createdBy: 'user-002',
  },
  {
    id: 'key-003',
    name: '第三方集成密钥',
    key: 'sk-intg-*********************ghi789',
    status: 'active',
    permissions: ['agent:use'],
    rateLimit: 500,
    usageCount: 23456,
    lastUsedAt: '2024-02-06T16:45:00Z',
    expiresAt: '2024-12-31T00:00:00Z',
    createdAt: '2024-01-25T11:00:00Z',
    createdBy: 'user-001',
  },
  {
    id: 'key-004',
    name: '临时测试密钥',
    key: 'sk-temp-*********************jkl012',
    status: 'expired',
    permissions: ['agent:read'],
    rateLimit: 50,
    usageCount: 234,
    lastUsedAt: '2024-01-30T10:20:00Z',
    expiresAt: '2024-02-01T00:00:00Z',
    createdAt: '2024-01-28T09:00:00Z',
    createdBy: 'user-003',
  },
];

// 审计日志Mock数据
export const mockAuditLogs: AuditLog[] = [
  {
    id: 'log-001',
    userId: 'user-001',
    userName: '系统管理员',
    action: 'agent.create',
    resource: 'agent-012',
    resourceName: '新建智能助手',
    details: { name: '新建智能助手', model: 'GPT-4' },
    ip: '192.168.1.100',
    userAgent: 'Mozilla/5.0',
    status: 'success',
    timestamp: '2024-02-07T10:30:00Z',
  },
  {
    id: 'log-002',
    userId: 'user-002',
    userName: '张三',
    action: 'knowledge.upload',
    resource: 'kb-001',
    resourceName: '产品文档知识库',
    details: { fileName: 'API文档v2.0.pdf', size: 2.4 },
    ip: '192.168.1.101',
    userAgent: 'Mozilla/5.0',
    status: 'success',
    timestamp: '2024-02-07T09:15:00Z',
  },
  {
    id: 'log-003',
    userId: 'user-003',
    userName: '李四',
    action: 'user.login',
    resource: 'user-003',
    resourceName: '李四',
    details: { method: 'password' },
    ip: '192.168.1.102',
    userAgent: 'Mozilla/5.0',
    status: 'success',
    timestamp: '2024-02-07T08:45:00Z',
  },
  {
    id: 'log-004',
    userId: 'user-004',
    userName: '王五',
    action: 'agent.delete',
    resource: 'agent-008',
    resourceName: '旧版助手',
    details: { reason: '已废弃' },
    ip: '192.168.1.103',
    userAgent: 'Mozilla/5.0',
    status: 'success',
    timestamp: '2024-02-06T16:30:00Z',
  },
  {
    id: 'log-005',
    userId: 'user-002',
    userName: '张三',
    action: 'apikey.create',
    resource: 'key-005',
    resourceName: '新API密钥',
    details: { permissions: ['agent:use'], rateLimit: 1000 },
    ip: '192.168.1.101',
    userAgent: 'Mozilla/5.0',
    status: 'success',
    timestamp: '2024-02-06T15:20:00Z',
  },
];

// 系统告警Mock数据
export const mockSystemAlerts: SystemAlert[] = [
  {
    id: 'alert-001',
    type: 'error',
    title: 'API调用失败率过高',
    message: '过去1小时内API调用失败率达到15%，超过阈值10%',
    source: 'monitoring',
    severity: 'high',
    status: 'active',
    count: 1,
    firstOccurredAt: '2024-02-07T10:00:00Z',
    lastOccurredAt: '2024-02-07T10:00:00Z',
    acknowledgedBy: null,
  },
  {
    id: 'alert-002',
    type: 'warning',
    title: '存储空间不足',
    message: '知识库存储空间使用率达到85%，建议清理或扩容',
    source: 'system',
    severity: 'medium',
    status: 'active',
    count: 3,
    firstOccurredAt: '2024-02-06T14:30:00Z',
    lastOccurredAt: '2024-02-07T09:30:00Z',
    acknowledgedBy: null,
  },
  {
    id: 'alert-003',
    type: 'info',
    title: '系统更新可用',
    message: '检测到新版本v2.1.0，包含性能优化和bug修复',
    source: 'system',
    severity: 'low',
    status: 'acknowledged',
    count: 1,
    firstOccurredAt: '2024-02-05T10:00:00Z',
    lastOccurredAt: '2024-02-05T10:00:00Z',
    acknowledgedBy: 'user-001',
    acknowledgedAt: '2024-02-05T11:00:00Z',
  },
];

// 系统设置Mock数据
export const mockSystemSettings: SystemSettings = {
  basic: {
    siteName: '融创Agent平台',
    siteUrl: 'https://agent.example.com',
    logo: '/logo.png',
    favicon: '/favicon.ico',
    timezone: 'Asia/Shanghai',
    language: 'zh-CN',
  },
  security: {
    passwordMinLength: 8,
    passwordRequireUppercase: true,
    passwordRequireNumber: true,
    passwordRequireSpecial: true,
    sessionTimeout: 7200,
    maxLoginAttempts: 5,
    lockoutDuration: 1800,
    enableTwoFactor: false,
  },
  notification: {
    enableEmail: true,
    emailProvider: 'smtp',
    smtpHost: 'smtp.example.com',
    smtpPort: 587,
    smtpUser: 'noreply@example.com',
    smtpFrom: 'noreply@example.com',
    enableWebhook: true,
    webhookUrl: 'https://webhook.example.com/notify',
  },
  storage: {
    provider: 'aliyun-oss',
    region: 'cn-hangzhou',
    bucket: 'agent-platform',
    maxFileSize: 104857600,
    allowedFileTypes: ['.pdf', '.docx', '.txt', '.md'],
  },
  model: {
    defaultProvider: 'openai',
    defaultModel: 'gpt-3.5-turbo',
    maxTokens: 4096,
    temperature: 0.7,
    timeout: 30000,
  },
  rateLimit: {
    enableRateLimit: true,
    defaultLimit: 100,
    windowSize: 60,
    enableIpWhitelist: false,
    ipWhitelist: [],
  },
};

// 权限Mock数据：直接由 56 条目录派生，mock 侧不再维护第二份字面量（R-7 防漂移）
export const mockPermissions = PERMISSION_CATALOG.map((item, index) => ({
  id: `perm-${String(index + 1).padStart(3, '0')}`,
  code: item.code,
  name: item.name,
  description: item.description,
}));
