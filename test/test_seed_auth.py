"""权限种子语义测试（init_data.seed_auth）。

覆盖：目录 56 条 / 3 角色 / 角色权限数 56-37-12 / 3 个演示账号 / 幂等 /
已有用户时仍补齐 viewer 角色（R-5）/ --force-auth 全量重建 / 旧通配码只提示不删除。
"""

import pytest
from sqlalchemy import func, select


@pytest.mark.asyncio
async def test_seed_auth_creates_56_permissions_from_catalog(db):
    from init_data import seed_auth
    from src.modules.permission.model import Permission
    from src.modules.rbac.model import ALL_PERMISSION_CODES

    await seed_auth(db)
    await db.commit()
    codes = set(await db.scalars(select(Permission.code)))
    assert codes == set(ALL_PERMISSION_CODES)
    assert not any(code.endswith(":*") for code in codes)


@pytest.mark.asyncio
async def test_seed_auth_creates_three_roles_and_role_permission_counts(db):
    from init_data import seed_auth
    from src.modules.role.model import Role

    await seed_auth(db)
    await db.commit()
    assert {r.code for r in await db.scalars(select(Role))} == {"admin", "operator", "viewer"}
    for code, expected in (("admin", 56), ("operator", 37), ("viewer", 12)):
        role = await db.scalar(select(Role).where(Role.code == code))
        assert len(role.permissions) == expected, code


@pytest.mark.asyncio
async def test_seed_auth_creates_three_demo_accounts_with_correct_roles(db):
    from init_data import seed_auth
    from src.modules.user.model import User

    await seed_auth(db)
    await db.commit()
    for username, expected_role, expected_superuser in (
        ("admin", "admin", True),
        ("operator", "operator", False),
        ("viewer", "viewer", False),
    ):
        user = await db.scalar(select(User).where(User.username == username))
        assert user is not None, username
        assert user.is_superuser is expected_superuser
        assert {r.code for r in user.roles} == {expected_role}


@pytest.mark.asyncio
async def test_seed_auth_is_idempotent(db):
    from init_data import seed_auth
    from src.modules.permission.model import Permission
    from src.modules.role.model import Role
    from src.modules.user.model import User

    await seed_auth(db)
    await db.commit()
    first = (
        await db.scalar(select(func.count(Permission.id))),
        await db.scalar(select(func.count(Role.id))),
        await db.scalar(select(func.count(User.id))),
    )
    await seed_auth(db)  # 第二次不得报错、不得重复插入
    await db.commit()
    second = (
        await db.scalar(select(func.count(Permission.id))),
        await db.scalar(select(func.count(Role.id))),
        await db.scalar(select(func.count(User.id))),
    )
    assert first == second == (56, 3, 3)


@pytest.mark.asyncio
async def test_seed_auth_backfills_viewer_role_when_db_already_has_users(db):
    """R-5：库里已有用户（无权限无角色）时仍要补齐 56 权限 + 3 角色"""
    from init_data import seed_auth
    from src.modules.permission.model import Permission
    from src.modules.role.model import Role
    from src.modules.user.model import User
    from src.utils.password_utils import hash_password

    legacy = User(
        username="zhangsan", email="zs@example.com", hashed_password=hash_password("123456")
    )
    db.add(legacy)
    await db.commit()

    await seed_auth(db)
    await db.commit()
    assert (await db.scalar(select(func.count(Permission.id)))) == 56
    assert {r.code for r in await db.scalars(select(Role))} == {"admin", "operator", "viewer"}
    assert legacy.id is not None  # 既有用户不被删


@pytest.mark.asyncio
async def test_seed_auth_keeps_legacy_wildcard_and_warns(db, capsys):
    """非 force 分支不自动删旧通配码，只打印 --force-auth 提示"""
    from init_data import seed_auth
    from src.modules.permission.model import Permission

    db.add(Permission(code="agent:*", name="旧", description="旧通配码"))
    await db.commit()

    await seed_auth(db)
    await db.commit()
    codes = set(await db.scalars(select(Permission.code)))
    assert "agent:*" in codes  # 不自动删除
    assert len(codes) == 57  # 56 + 1 条旧码
    assert "--force-auth" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_force_auth_rebuilds_catalog_from_legacy_state(db):
    """force：旧目录 → 56 条；旧通配码消失；3 角色齐；非演示用户保留但角色绑定清空"""
    from init_data import seed_auth
    from src.modules.permission.model import Permission
    from src.modules.role.model import Role
    from src.modules.user.model import User
    from src.utils.password_utils import hash_password

    # 造 V1 旧库形态：旧权限 2 条（含通配码）+ admin/operator 两角色 + 手工用户绑定 operator
    db.add_all([
        Permission(code="agent:*", name="Agent管理", description=None),
        Permission(code="user:list", name="查看用户", description=None),
    ])
    admin_role = Role(code="admin", name="管理员", description=None)
    operator_role = Role(code="operator", name="运营人员", description=None)
    db.add_all([admin_role, operator_role])
    await db.flush()
    legacy = User(
        username="zhangsan", email="zs@example.com", hashed_password=hash_password("123456")
    )
    legacy.roles = [operator_role]
    db.add(legacy)
    await db.commit()

    await seed_auth(db, force=True)
    await db.commit()

    codes = set(await db.scalars(select(Permission.code)))
    assert not any(code.endswith(":*") for code in codes)
    assert len(codes) == 56
    assert {r.code for r in await db.scalars(select(Role))} == {"admin", "operator", "viewer"}

    await db.refresh(legacy)
    assert legacy.roles == []  # 用户保留、角色绑定清空（需重新分配）


@pytest.mark.asyncio
async def test_force_auth_is_repeatable(db):
    from init_data import seed_auth
    from src.modules.permission.model import Permission

    await seed_auth(db, force=True)
    await db.commit()
    first = await db.scalar(select(func.count(Permission.id)))
    await seed_auth(db, force=True)
    await db.commit()
    assert (await db.scalar(select(func.count(Permission.id)))) == first == 56


@pytest.mark.asyncio
async def test_main_accepts_force_auth_flag(monkeypatch, db_engine):
    import init_data

    called: dict[str, bool] = {}

    async def fake_seed_auth(db, *, force: bool = False) -> None:
        called["force"] = force

    async def noop(db) -> None:
        return None

    monkeypatch.setattr(init_data, "seed_auth", fake_seed_auth)
    for name in (
        "seed_providers_and_models",
        "seed_prompts",
        "seed_knowledge",
        "seed_tools",
        "seed_agents",
    ):
        monkeypatch.setattr(init_data, name, noop)
    # 顶层 engine / sessionmaker 指向开发库，必须换成内存库，否则测试会写 rongchuang.db
    monkeypatch.setattr(init_data, "engine", db_engine.engine)
    monkeypatch.setattr(init_data, "AsyncSessionLocal", db_engine.sessionmaker)

    await init_data.main(["--force-auth"])
    assert called["force"] is True
