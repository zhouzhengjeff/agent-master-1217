"""RBAC 授权模块的数据访问层。

聚合查询刻意使用**显式 join**（permissions ← role_permissions ← user_roles），
不迭代 `user.roles[i].permissions` 懒加载关系属性：后者与 ORM 的 lazy 配置耦合，
一旦有人把 `lazy="selectin"` 改回默认或改用 select 投影，就会抛 MissingGreenlet 500
（overview-plan R-2 / 决定 D-07）。
"""

from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.permission.model import Permission
from src.modules.role.model import Role, role_permissions, user_roles


class RbacRepository:
    """权限聚合与权限种子写入的数据访问封装（不含任何业务判定）"""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ==================== 聚合查询（授权判定用） ====================

    async def get_permission_codes(self, user_id: int) -> set[str]:
        """聚合用户的全部权限编码：各角色权限的并集去重；无角色返回空集合。

        Args:
            user_id: 用户主键（传 id 而非 User 对象，避免与 ORM 加载状态耦合）。

        Returns:
            权限编码集合，无权限时为空集合。
        """
        stmt = (
            select(Permission.code)
            .distinct()
            .join(role_permissions, role_permissions.c.permission_id == Permission.id)
            .join(user_roles, user_roles.c.role_id == role_permissions.c.role_id)
            .where(user_roles.c.user_id == user_id)
        )
        rows = (await self.db.execute(stmt)).scalars().all()
        return set(rows)

    # ==================== 目录读取（种子差量与展示用） ====================

    async def get_roles(self, user_id: int) -> list[Role]:
        """显式查询用户绑定的角色（不读 `user.roles` 懒加载属性，避免分离实例异常）"""
        stmt = (
            select(Role)
            .join(user_roles, user_roles.c.role_id == Role.id)
            .where(user_roles.c.user_id == user_id)
            .order_by(Role.id)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_permission_codes(self) -> set[str]:
        """库内现有权限编码集合"""
        rows = (await self.db.execute(select(Permission.code))).scalars().all()
        return set(rows)

    async def list_role_codes(self) -> set[str]:
        """库内现有角色编码集合"""
        rows = (await self.db.execute(select(Role.code))).scalars().all()
        return set(rows)

    async def list_wildcard_codes(self, limit: int = 3) -> list[str]:
        """库内以 `:*` 结尾的旧通配编码样例（陈旧种子检测用，只读）"""
        stmt = select(Permission.code).where(Permission.code.like("%:*")).limit(limit)
        return list((await self.db.execute(stmt)).scalars().all())

    # ==================== 种子写入（差量补齐 / 全量重建） ====================

    async def create_permissions(self, defs: Iterable[tuple[str, str, str]]) -> int:
        """按 (code, name, description) 插入缺失的权限行。

        Args:
            defs: 待写入的权限定义三元组序列。

        Returns:
            实际插入的行数。
        """
        existing = await self.list_permission_codes()
        rows: list[dict[str, Any]] = [
            {"code": code, "name": name, "description": description or None}
            for code, name, description in defs
            if code not in existing
        ]
        if not rows:
            return 0
        await self.db.execute(insert(Permission).values(rows))
        await self.db.flush()
        return len(rows)

    async def create_roles(self, defs: Iterable[tuple[str, str, str]]) -> dict[str, int]:
        """按 (code, name, description) 插入缺失的角色行。

        Args:
            defs: 待写入的角色定义三元组序列。

        Returns:
            全部目标角色（含库内已存在的）的 code → id 映射。
        """
        wanted = list(defs)
        existing = {
            code: role_id
            for code, role_id in (
                await self.db.execute(
                    select(Role.code, Role.id).where(Role.code.in_([c for c, _, _ in wanted]))
                )
            ).all()
        }
        missing = [
            {"code": code, "name": name, "description": desc or None}
            for code, name, desc in wanted
            if code not in existing
        ]
        if missing:
            await self.db.execute(insert(Role).values(missing))
            await self.db.flush()
            for code, _, _ in wanted:
                if code not in existing:
                    existing[code] = await self.db.scalar(
                        select(Role.id).where(Role.code == code)
                    )
        return existing

    async def link_role_permissions(
        self, role_ids: Mapping[str, int], mapping: Mapping[str, Iterable[str]]
    ) -> int:
        """补齐角色 → 权限映射，已存在的 (role_id, permission_id) 跳过。

        Args:
            role_ids: 角色 code → 角色 id。
            mapping: 角色 code → 该角色应有的权限编码集合。

        Returns:
            实际插入的映射行数。
        """
        perm_ids = {
            code: perm_id
            for code, perm_id in (
                await self.db.execute(select(Permission.code, Permission.id))
            ).all()
        }
        existing_links = {
            (row.role_id, row.permission_id)
            for row in (
                await self.db.execute(
                    select(role_permissions.c.role_id, role_permissions.c.permission_id)
                )
            ).all()
        }
        rows: list[dict[str, int]] = []
        for role_code, permission_codes in mapping.items():
            role_id = role_ids.get(role_code)
            if role_id is None:
                continue
            for permission_code in sorted(permission_codes):
                permission_id = perm_ids.get(permission_code)
                if permission_id is None:
                    continue
                if (role_id, permission_id) not in existing_links:
                    rows.append({"role_id": role_id, "permission_id": permission_id})
                    existing_links.add((role_id, permission_id))
        if not rows:
            return 0
        await self.db.execute(insert(role_permissions).values(rows))
        await self.db.flush()
        return len(rows)

    async def link_user_roles(
        self,
        user_ids: Mapping[str, int],
        role_ids: Mapping[str, int],
        role_code_by_username: Mapping[str, str],
    ) -> int:
        """补齐用户 → 角色绑定，已存在的 (user_id, role_id) 跳过。

        Args:
            user_ids: 用户名 → 用户 id。
            role_ids: 角色 code → 角色 id。
            role_code_by_username: 用户名 → 应绑定的角色 code。

        Returns:
            实际插入的绑定行数。
        """
        existing = {
            (row.user_id, row.role_id)
            for row in (
                await self.db.execute(select(user_roles.c.user_id, user_roles.c.role_id))
            ).all()
        }
        rows: list[dict[str, int]] = []
        for username, user_id in user_ids.items():
            role_id = role_ids.get(role_code_by_username.get(username, ""))
            if role_id is None:
                continue
            if (user_id, role_id) not in existing:
                rows.append({"user_id": user_id, "role_id": role_id})
                existing.add((user_id, role_id))
        if not rows:
            return 0
        await self.db.execute(insert(user_roles).values(rows))
        await self.db.flush()
        return len(rows)

    async def clear_auth_data(self) -> None:
        """清空四张 RBAC 表，为全量重建做准备。

        删除顺序固定（先子表后主表，避免外键违规）：
        role_permissions → user_roles → permissions → roles。
        刻意不碰 users 与业务演示表：非演示用户的账号必须保留
        （overview-plan R-6：静默扩大删除范围是已知风险）。
        """
        for table in (role_permissions, user_roles, Permission, Role):
            await self.db.execute(delete(table))
        await self.db.flush()
