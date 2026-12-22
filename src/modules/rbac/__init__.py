"""RBAC 授权模块：权限目录、权限聚合、权限校验依赖与权限下发接口。

分层（自上而下，单向依赖）：
- api.py        HTTP 层：权限下发接口 GET /api/v1/auth/permissions
- deps.py       授权依赖工厂：require_permission(code)，挂在各业务路由上
- service.py    业务层：权限集合聚合、权限下发载荷组装、单编码判定
- repository.py 数据层：permissions ← role_permissions ← user_roles 显式 join 聚合
- model.py      领域模型与常量：权限目录（56 条）、预置角色、角色权限映射、演示账号
- schema.py     Pydantic 载荷：RoleBrief / UserPermissionsRead

约定（docs/design/plans/overview-plan.md §9）：
- 权限编码格式 `模块:操作`，小写，禁止通配符 `*`；56 条以 model.py 为唯一来源。
- 权限每请求实时聚合：不写进 JWT、不做登录快照、不做缓存。
- 越权 → BizException(code=403) → HTTP 200 + {"code":403,...}；未登录 → code=401。
- is_superuser=True 绕过全部权限判定。
"""
