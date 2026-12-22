"""RBAC 授权模块的业务层。

职责：把 repository 的聚合结果加工成授权判定与权限下发载荷。
本层不 import 任何 HTTP 相关类型（Request/Response），也不直接发 SQL
（overview-plan 分层原则：Service 不碰 HTTP、不直接碰数据库）。
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.rbac.model import ALL_PERMISSION_CODES
from src.modules.rbac.repository import RbacRepository
from src.modules.rbac.schema import RoleBrief, UserPermissionsRead
from src.modules.user.model import User


class RbacService:
    """授权判定与权限下发"""

    def __init__(self, db: AsyncSession) -> None:
        self.repo = RbacRepository(db)

    async def get_permission_codes(self, user: User) -> set[str]:
        """取当前用户的有效权限编码集合（超管 = 全目录）。

        Args:
            user: 已登录用户 ORM 对象。

        Returns:
            权限编码集合。超管直接返回全目录，不做数据库查询。
        """
        if user.is_superuser:
            return set(ALL_PERMISSION_CODES)
        return await self.repo.get_permission_codes(user.id)

    async def user_has_permission(self, user: User, code: str) -> bool:
        """判定用户是否持有某个权限编码。

        超管恒为 True；非超管按实时聚合结果判定（每请求一次 SELECT，无缓存）。
        """
        if user.is_superuser:
            return True
        return code in await self.repo.get_permission_codes(user.id)

    async def get_user_permissions(self, user: User) -> UserPermissionsRead:
        """组装权限下发载荷：角色列表 + 权限编码列表。

        超管下发全量目录，前端因此无需特判（决定 D-12）。
        角色与权限均走显式查询，不读 `user.roles` 懒加载关系属性
        （分离实例或 select 投影状态下读它会抛 DetachedInstanceError / MissingGreenlet）；
        权限按字典序排序，保证前端渲染与测试断言稳定。
        """
        codes = await self.get_permission_codes(user)
        roles = await self.repo.get_roles(user.id)
        return UserPermissionsRead(
            is_superuser=user.is_superuser,
            roles=[RoleBrief(code=role.code, name=role.name) for role in roles],
            permissions=sorted(codes),
        )
