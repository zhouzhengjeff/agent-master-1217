"""测试基建自检（Task 2）

验证 conftest.py 提供的 5 个 fixture：
- db_engine、db、seed_rbac、client、auth_headers
"""

import pytest

from src.modules.rbac.model import ALL_PERMISSION_CODES


@pytest.mark.asyncio
async def test_seed_rbac_creates_56_permissions_and_3_roles(db, seed_rbac):
    """灌入 56 权限 + 3 角色"""
    from sqlalchemy import func, select

    from src.modules.permission.model import Permission
    from src.modules.role.model import Role

    perm_count = (await db.scalar(select(func.count(Permission.id))))
    assert perm_count == 56

    codes = {r.code for r in (await db.scalars(select(Role)))}
    assert codes == {"admin", "operator", "viewer"}


@pytest.mark.asyncio
async def test_seed_rbac_permission_counts_match_spec(db, seed_rbac):
    """权限集：admin 56 / operator 37 / viewer 12（PRD V3，D-06 的 13 抉择按 PRD 执行）"""
    from sqlalchemy import select

    from src.modules.role.model import Role

    for name, expected in (("admin", 56), ("operator", 37), ("viewer", 12)):
        role = await db.scalar(select(Role).where(Role.code == name))
        assert len(role.permissions) == expected, f"{name} 应有 {expected} 条权限"


@pytest.mark.asyncio
async def test_seed_rbac_marks_only_admin_as_superuser(seed_rbac):
    """仅 admin.is_superuser = True"""
    assert seed_rbac["admin"]["user"].is_superuser is True
    assert seed_rbac["operator"]["user"].is_superuser is False
    assert seed_rbac["viewer"]["user"].is_superuser is False


@pytest.mark.asyncio
async def test_client_gets_401_without_token(client):
    """未带 token → HTTP 200 + code 401"""
    resp = await client.get("/api/v1/users/me")
    assert resp.status_code == 200
    assert resp.json()["code"] == 401


@pytest.mark.asyncio
async def test_client_gets_me_with_token(client, seed_rbac, auth_headers):
    """带 token → 正常返回用户信息"""
    headers = await auth_headers(client, seed_rbac, "operator")
    resp = await client.get("/api/v1/users/me", headers=headers)
    assert resp.json()["data"]["username"] == "operator"


@pytest.mark.asyncio
async def test_seed_rbac_operator_has_no_delete_codes(db, seed_rbac):
    """operator 不含任何 :delete 编码（D-05 设计）"""
    from sqlalchemy import select

    from src.modules.role.model import Role

    op_role = await db.scalar(select(Role).where(Role.code == "operator"))
    delete_codes = {p.code for p in op_role.permissions if p.code.endswith(":delete")}
    assert delete_codes == set()


@pytest.mark.asyncio
async def test_seed_rbac_admin_has_full_codes(db, seed_rbac):
    """admin 拥有全部 56 条权限"""
    from sqlalchemy import select

    from src.modules.role.model import Role

    admin_role = await db.scalar(select(Role).where(Role.code == "admin"))
    admin_codes = {p.code for p in admin_role.permissions}
    assert admin_codes == ALL_PERMISSION_CODES