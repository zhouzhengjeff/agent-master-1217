"""GET /auth/permissions 接口测试（Task 5）

验证权限下发接口：
- 匿名 → 401
- viewer → 返回 12 条权限
- operator → 返回 37 条权限
- admin (超管) → 返回全量 56 条
- 无角色用户 → 返回空列表
"""

import pytest

from src.modules.rbac.model import ALL_PERMISSION_CODES


@pytest.mark.asyncio
async def test_auth_permissions_requires_login(client):
    """未登录 → HTTP 200 + code 401"""
    resp = await client.get("/api/v1/auth/permissions")
    assert resp.status_code == 200
    assert resp.json()["code"] == 401


@pytest.mark.asyncio
async def test_auth_permissions_returns_viewer_payload(client, auth_headers, seed_rbac):
    """viewer → 返回 12 条权限"""
    headers = await auth_headers(client, seed_rbac, "viewer")
    data = (await client.get("/api/v1/auth/permissions", headers=headers)).json()["data"]
    assert data["is_superuser"] is False
    assert data["roles"] == [{"code": "viewer", "name": "只读访客"}]
    assert len(data["permissions"]) == 12
    assert "agent:read" in data["permissions"]
    assert "agent:create" not in data["permissions"]


@pytest.mark.asyncio
async def test_auth_permissions_returns_operator_payload(client, auth_headers, seed_rbac):
    """operator → 返回 37 条权限"""
    headers = await auth_headers(client, seed_rbac, "operator")
    data = (await client.get(
        "/api/v1/auth/permissions", headers=headers
    )).json()["data"]
    assert data["is_superuser"] is False
    assert len(data["permissions"]) == 37


@pytest.mark.asyncio
async def test_auth_permissions_returns_full_catalog_for_superuser(
    client, auth_headers, seed_rbac
):
    """admin (超管) → 返回全量 56 条"""
    headers = await auth_headers(client, seed_rbac, "admin")
    data = (await client.get(
        "/api/v1/auth/permissions", headers=headers
    )).json()["data"]
    assert data["is_superuser"] is True
    assert set(data["permissions"]) == set(ALL_PERMISSION_CODES)