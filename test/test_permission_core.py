"""权限聚合函数 + require_permission 单测（Task 3/4）

测试：
1. `get_user_permission_codes`：viewer 12 条并集 / operator 37 条且无 `:delete` / 无角色用户空集 / select 投影 下正确
2. `require_permission`：超管绕过 / 有权限放行 / 无权限 403 / 403 早于业务体 / checker._required_permission
3. 聚合异常不被转成 401
"""

import pytest
import pytest_asyncio
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from src.modules.rbac.deps import require_permission
from src.modules.rbac.repository import RbacRepository
from src.core.exceptions import (
    ERR_FORBIDDEN_MSG,
    ERROR_CODE_401,
    register_exception_handlers,
)
from src.modules.user.model import User


PROBE_REQUIRED = "agent:create"


def build_probe_app() -> FastAPI:
    """探针 app：用于测试 require_permission 的三态行为"""
    app = FastAPI()

    @app.delete("/probe", dependencies=[Depends(require_permission(PROBE_REQUIRED))])
    async def probe():
        """业务体：一旦被执行就置位（若 403，永远不会执行）"""
        return {"code": 200, "message": "success", "data": "ok"}

    @app.delete("/probe-unknown", dependencies=[Depends(require_permission("not_in_catalog:xyz"))])
    async def probe_unknown():
        """探针：admin (超管) 放行，operator/viewer 403"""
        return {"code": 200, "message": "success", "data": "ok"}

    register_exception_handlers(app)
    return app


@pytest_asyncio.fixture
async def probe_client(db):
    """探针 app 接到 conftest 的 db 上。本 Task 早于 api-permission-wiring，
    业务路由尚未挂权限，所以三态判定用自己的探针路由 `/probe`。"""
    from src.infra.database import get_db

    async def _override_db():
        yield db

    app = build_probe_app()
    app.dependency_overrides[get_db] = _override_db
    # raise_app_exceptions=False：未捕获异常由 Starlette ServerErrorMiddleware 转成
    # 500 响应后再抛出，httpx 默认会把它重新抛给调用方；这里要读的是响应体，
    # 因此关闭重抛（断言"聚合异常不被转成 401"需要看到 code=500）。
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
    ) as probe:
        yield probe
    app.dependency_overrides.clear()


# ==================== get_user_permission_codes 测试 ====================


@pytest.mark.asyncio
async def test_get_user_permission_codes_union(db, seed_rbac):
    """viewer → 返回 12 条权限（并集）"""
    codes = await RbacRepository(db).get_permission_codes(seed_rbac["viewer"]["user"].id)
    expected = {
        "agent:read",
        "agent:version",
        "model:read",
        "provider:read",
        "prompt:read",
        "knowledge:read",
        "knowledge:document:read",
        "knowledge:segment:read",
        "tool:read",
        "system:user:list",
        "system:role:list",
        "system:permission:list",
    }
    assert codes == expected


@pytest.mark.asyncio
async def test_get_user_permission_codes_operator_has_no_delete_codes(db, seed_rbac):
    """operator → 37 条且无 `:delete` 编码（D-05 设计）"""
    codes = await RbacRepository(db).get_permission_codes(seed_rbac["operator"]["user"].id)
    assert len(codes) == 37
    assert not any(c.endswith(":delete") for c in codes)


@pytest.mark.asyncio
async def test_get_user_permission_codes_empty_for_roleless_user(db, seed_rbac):
    """无角色用户 → 空集合"""
    from src.utils.password_utils import hash_password

    lonely = User(
        username="lonely",
        email="lonely@example.com",
        hashed_password=hash_password("123456"),
    )
    db.add(lonely)
    await db.commit()
    assert await RbacRepository(db).get_permission_codes(lonely.id) == set()


@pytest.mark.asyncio
async def test_get_user_permission_codes_does_not_depend_on_loaded_relationships(
    db, seed_rbac
):
    """投影 select User.id, User.username（无 roles）仍能正确聚合"""
    from sqlalchemy import select

    from src.modules.user.model import User

    row = (
        await db.execute(
            select(User.id, User.username).where(
                User.id == seed_rbac["viewer"]["user"].id
            )
        )
    ).one()
    codes = await RbacRepository(db).get_permission_codes(row.id)
    assert "agent:read" in codes and "agent:delete" not in codes


# ==================== require_permission 测试 ====================


@pytest.mark.asyncio
async def test_require_permission_superuser_bypasses(probe_client, seed_rbac, auth_headers):
    """admin (超管) 绕过权限校验"""
    headers = await auth_headers(probe_client, seed_rbac, "admin")
    resp = await probe_client.delete("/probe", headers=headers)
    assert resp.json()["data"] == "ok"


@pytest.mark.asyncio
async def test_require_permission_grants_when_code_present(
    probe_client, seed_rbac, auth_headers
):
    """operator 有 agent:create → 放行"""
    headers = await auth_headers(probe_client, seed_rbac, "operator")
    resp = await probe_client.delete("/probe", headers=headers)
    assert resp.json()["data"] == "ok"


@pytest.mark.asyncio
async def test_require_permission_denies_with_business_code_403(
    probe_client, seed_rbac, auth_headers
):
    """viewer 没有 agent:create → 403"""
    headers = await auth_headers(probe_client, seed_rbac, "viewer")
    resp = await probe_client.delete("/probe", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 403 and body["message"] == ERR_FORBIDDEN_MSG and body["data"] is None


@pytest.mark.asyncio
async def test_require_permission_denies_before_business_body_runs(
    probe_client, seed_rbac, auth_headers
):
    """403 发生在业务体之前（probe 端点从未被调用）"""
    headers = await auth_headers(probe_client, seed_rbac, "viewer")
    await probe_client.delete("/probe", headers=headers)
    # 若业务体执行，response 会有 data="ok"；403 时 data=null
    body = (await probe_client.delete("/probe", headers=headers)).json()
    assert body["data"] is None  # null 表示业务体未执行


@pytest.mark.asyncio
async def test_require_permission_records_required_code_for_guard_tests():
    """checker 函数对象上的 _required_permission 属性"""
    checker = require_permission("agent:delete")
    assert checker._required_permission == "agent:delete"


@pytest.mark.asyncio
async def test_require_permission_superuser_bypasses_unknown_code(
    probe_client, seed_rbac, auth_headers
):
    """admin (超管) 绕过 "not_in_catalog:xyz" → 放行"""
    headers = await auth_headers(probe_client, seed_rbac, "admin")
    resp = await probe_client.delete("/probe-unknown", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"] == "ok"


@pytest.mark.asyncio
async def test_require_permission_denies_unknown_code_for_non_superuser(
    probe_client, seed_rbac, auth_headers
):
    """operator/viewer 没有 "not_in_catalog:xyz" → 403"""
    for username in ("operator", "viewer"):
        headers = await auth_headers(probe_client, seed_rbac, username)
        resp = await probe_client.delete("/probe-unknown", headers=headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["code"] == 403 and body["message"] == ERR_FORBIDDEN_MSG


@pytest.mark.asyncio
async def test_require_permission_aggregate_exception_not_401(
    probe_client, seed_rbac, auth_headers
):
    """聚合函数抛错不被 get_current_user 捕获转成 401"""
    from unittest.mock import patch

    # 桩化 repository 的聚合方法让它抛 RuntimeError
    with patch.object(
        RbacRepository,
        "get_permission_codes",
        side_effect=RuntimeError("boom"),
    ):
        headers = await auth_headers(probe_client, seed_rbac, "viewer")
        resp = await probe_client.delete("/probe", headers=headers)
        # 聚合异常冒泡到全局 handler → HTTP 500（而不是被转成 401）
        assert resp.status_code == 500
        assert resp.json()["code"] != ERROR_CODE_401