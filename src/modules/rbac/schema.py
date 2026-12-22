"""RBAC 授权模块的 Pydantic 载荷。"""

from pydantic import BaseModel


class RoleBrief(BaseModel):
    """角色简要信息（权限下发接口的角色项）"""

    code: str
    name: str


class UserPermissionsRead(BaseModel):
    """当前用户权限下发结果。

    超管的 permissions 为全量目录（前端因此无需特判）；非超管为实时聚合结果。
    permissions 按字典序排序，保证前端与测试断言稳定。
    """

    is_superuser: bool
    roles: list[RoleBrief]
    permissions: list[str]
