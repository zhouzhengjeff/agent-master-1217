"""rbac 包分层契约测试

锁定用户新增的结构性要求：授权功能独立成包 src/modules/rbac/，
按 api.py / service.py / repository.py / model.py / schema.py 分层。

本文件同时钉住"单一来源"与"归属转移"两件事：
- 权限目录常量与角色权限映射的唯一来源是 src.modules.rbac.model（src/core/permissions_catalog.py 已删除）
- GET /api/v1/auth/permissions 的实现归属 rbac 包（URL、响应契约不变）
- 授权依赖 require_permission 归属 src.modules.rbac.deps（src/core/deps.py 只保留 get_current_user / PageParams）
"""

import pytest
from fastapi.routing import APIRoute


def test_rbac_package_has_layered_modules():
    """rbac 包提供 model / schema / repository / service / deps / api 六个分层模块"""
    from src.modules.rbac import api, deps, model, repository, schema

    assert hasattr(model, "PERMISSION_CATALOG")
    assert hasattr(model, "ALL_PERMISSION_CODES")
    assert hasattr(model, "ROLE_PERMISSION_CODES")
    assert hasattr(schema, "RoleBrief")
    assert hasattr(schema, "UserPermissionsRead")
    assert hasattr(repository, "RbacRepository")
    assert hasattr(deps, "require_permission")
    assert hasattr(api, "router")


def test_permission_catalog_single_source_is_rbac_model():
    """权限目录不得再有第二份来源：src/core/permissions_catalog.py 已删除"""
    with pytest.raises(ModuleNotFoundError):
        import src.core.permissions_catalog  # noqa: F401


def test_core_deps_no_longer_own_authorization_logic():
    """core/deps.py 只保留登录态与分页，授权判定归 rbac 包"""
    from src.core import deps

    assert not hasattr(deps, "require_permission")
    assert not hasattr(deps, "get_user_permission_codes")


def test_permission_endpoint_is_implemented_in_rbac_module():
    """GET /api/v1/auth/permissions 的端点函数来自 rbac 包（URL 与路由数量不变）"""
    from src.main import create_app

    routes = [
        r
        for r in create_app().routes
        if isinstance(r, APIRoute) and r.path == "/api/v1/auth/permissions"
    ]
    assert len(routes) == 1
    assert routes[0].endpoint.__module__.startswith("src.modules.rbac")


def test_role_permission_mapping_is_a_model_constant():
    """三个角色的权限编码集合在 rbac.model 里唯一定义（admin 56 / operator 37 / viewer 12）"""
    from src.modules.rbac.model import (
        ALL_PERMISSION_CODES,
        DEMO_ACCOUNTS,
        ROLE_DEFS,
        ROLE_PERMISSION_CODES,
    )

    assert {code for code, _, _ in ROLE_DEFS} == {"admin", "operator", "viewer"}
    assert set(ROLE_PERMISSION_CODES) == {"admin", "operator", "viewer"}
    assert ROLE_PERMISSION_CODES["admin"] == ALL_PERMISSION_CODES
    assert len(ROLE_PERMISSION_CODES["operator"]) == 37
    assert len(ROLE_PERMISSION_CODES["viewer"]) == 12
    assert ROLE_PERMISSION_CODES["viewer"] <= ROLE_PERMISSION_CODES["operator"]
    assert not any(code.endswith(":delete") for code in ROLE_PERMISSION_CODES["operator"])
    assert [(u, r, s) for u, _, _, r, s in DEMO_ACCOUNTS] == [
        ("admin", "admin", True),
        ("operator", "operator", False),
        ("viewer", "viewer", False),
    ]


@pytest.mark.asyncio
async def test_rbac_service_returns_payload_for_non_superuser(db, seed_rbac):
    """service 层组装出权限下发结果（roles + permissions 排序稳定）"""
    from src.modules.rbac.service import RbacService

    payload = await RbacService(db).get_user_permissions(seed_rbac["viewer"]["user"])
    assert payload.is_superuser is False
    assert [(r.code, r.name) for r in payload.roles] == [("viewer", "只读访客")]
    assert len(payload.permissions) == 12
    assert payload.permissions == sorted(payload.permissions)


@pytest.mark.asyncio
async def test_rbac_service_returns_full_catalog_for_superuser(db, seed_rbac):
    """超管返回全量目录，前端无需特判"""
    from src.modules.rbac.model import ALL_PERMISSION_CODES
    from src.modules.rbac.service import RbacService

    payload = await RbacService(db).get_user_permissions(seed_rbac["admin"]["user"])
    assert payload.is_superuser is True
    assert set(payload.permissions) == set(ALL_PERMISSION_CODES)


@pytest.mark.asyncio
async def test_rbac_service_user_has_permission(db, seed_rbac):
    """service.user_has_permission：viewer 有 agent:read、无 agent:create"""
    from src.modules.rbac.service import RbacService

    svc = RbacService(db)
    viewer = seed_rbac["viewer"]["user"]
    assert await svc.user_has_permission(viewer, "agent:read") is True
    assert await svc.user_has_permission(viewer, "agent:create") is False
