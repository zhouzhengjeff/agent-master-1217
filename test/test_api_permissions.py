"""接口权限矩阵测试：72 个业务路由 × 四种身份（匿名 / viewer / operator / admin）。

映射唯一来源是 conftest.ROUTE_PERMISSIONS（与后端装饰器逐字一致），
角色可通性由 src.modules.rbac.model.ROLE_PERMISSION_CODES 推导，
因此"路由挂错编码"与"角色权限集漂移"都会在这里暴露。
"""

import pytest

from test.conftest import ROUTE_PERMISSIONS

from src.modules.rbac.model import ROLE_PERMISSION_CODES

# 占位符 → 哨兵 id（业务层找不到记录时返回 404/422，均在允许范围）
_SENTINELS = {
    "{agent_id}": "999999",
    "{model_id}": "999999",
    "{provider_id}": "999999",
    "{prompt_id}": "999999",
    "{kb_id}": "999999",
    "{doc_id}": "999999",
    "{seg_id}": "999999",
    "{tool_id}": "999999",
    "{user_id}": "999999",
    "{role_id}": "999999",
    "{permission_id}": "999999",
}


def _concrete(path: str) -> str:
    for placeholder, value in _SENTINELS.items():
        path = path.replace(placeholder, value)
    return path


CODED_ROUTES = [(m, p, c) for (m, p), c in sorted(ROUTE_PERMISSIONS.items()) if c]

ROLE_CASES = [
    (m, _concrete(p), c,
     c in ROLE_PERMISSION_CODES["viewer"],
     c in ROLE_PERMISSION_CODES["operator"])
    for m, p, c in CODED_ROUTES
]


@pytest.mark.asyncio
@pytest.mark.parametrize("method,path,code,viewer_ok,operator_ok", ROLE_CASES)
async def test_route_permission_matrix(
    client, seed_rbac, perm_matrix, method, path, code, viewer_ok, operator_ok
):
    """每个挂权限的业务路由：匿名 401、越权 403、有权放行"""
    await perm_matrix(
        method, path, code=code, viewer_ok=viewer_ok, operator_ok=operator_ok
    )


@pytest.mark.asyncio
async def test_operator_agent_list_returns_200(client, seed_rbac, auth_headers):
    """PRD §8.1(2)：operator 调 GET /agents 返回 200（空库也是 200）"""
    headers = await auth_headers(client, seed_rbac, "operator")
    body = (await client.get("/api/v1/agents", headers=headers)).json()
    assert body["code"] == 200 and body["data"]["items"] == []


@pytest.mark.asyncio
async def test_prompt_versions_share_prompt_read(client, seed_rbac, auth_headers):
    """prompt 版本列表并入 prompt:read（不新增 prompt:version）"""
    assert ROUTE_PERMISSIONS[("GET", "/api/v1/prompts/{prompt_id}/versions")] == "prompt:read"
    assert "prompt:version" not in ROUTE_PERMISSIONS.values()
    headers = await auth_headers(client, seed_rbac, "viewer")
    body = (await client.get("/api/v1/prompts/999999/versions", headers=headers)).json()
    assert body["code"] not in (401, 403)  # viewer 有 prompt:read → 可读版本


@pytest.mark.asyncio
async def test_agent_versions_use_dedicated_code(client, seed_rbac, auth_headers):
    """agent 版本列表用独立的 agent:version（与 prompt 规则不同，有意为之）"""
    assert ROUTE_PERMISSIONS[("GET", "/api/v1/agents/{agent_id}/versions")] == "agent:version"
    headers = await auth_headers(client, seed_rbac, "viewer")
    body = (await client.get("/api/v1/agents/999999/versions", headers=headers)).json()
    assert body["code"] not in (401, 403)  # viewer 有 agent:version


@pytest.mark.asyncio
async def test_enable_and_disable_share_one_code(client, seed_rbac, auth_headers):
    """工具的 enable/disable 共用一个编码 tool:enable；viewer 两者都 403"""
    assert ROUTE_PERMISSIONS[("POST", "/api/v1/tools/{tool_id}/enable")] == "tool:enable"
    assert ROUTE_PERMISSIONS[("POST", "/api/v1/tools/{tool_id}/disable")] == "tool:enable"
    headers = await auth_headers(client, seed_rbac, "viewer")
    for suffix in ("enable", "disable"):
        body = (await client.post(f"/api/v1/tools/999999/{suffix}", headers=headers)).json()
        assert body["code"] == 403


@pytest.mark.asyncio
async def test_document_upload_requires_upload_code(client, seed_rbac, auth_headers):
    """上传文档从"仅需登录"升级为需要 knowledge:document:upload；viewer 403"""
    assert (
        ROUTE_PERMISSIONS[("POST", "/api/v1/knowledge-bases/{kb_id}/documents")]
        == "knowledge:document:upload"
    )
    headers = await auth_headers(client, seed_rbac, "viewer")
    resp = await client.post("/api/v1/knowledge-bases/999999/documents", headers=headers)
    assert resp.json()["code"] == 403


@pytest.mark.asyncio
async def test_users_me_stays_login_only(client, seed_rbac, auth_headers):
    """GET /users/me 只需登录：viewer 也能读自己的资料"""
    assert ROUTE_PERMISSIONS[("GET", "/api/v1/users/me")] is None
    headers = await auth_headers(client, seed_rbac, "viewer")
    body = (await client.get("/api/v1/users/me", headers=headers)).json()
    assert body["code"] == 200 and body["data"]["username"] == "viewer"


@pytest.mark.asyncio
async def test_system_write_codes_are_not_granted_to_operator(client, seed_rbac, auth_headers):
    """operator 对系统管理只有 list 权限：全部写操作 403"""
    headers = await auth_headers(client, seed_rbac, "operator")
    for method, path in (
        ("POST", "/api/v1/users"),
        ("PUT", "/api/v1/users/999999/roles"),
        ("DELETE", "/api/v1/users/999999"),
        ("POST", "/api/v1/roles"),
        ("PUT", "/api/v1/roles/999999"),
        ("DELETE", "/api/v1/roles/999999"),
        ("PUT", "/api/v1/roles/999999/permissions"),
        ("POST", "/api/v1/permissions"),
        ("PUT", "/api/v1/permissions/999999"),
        ("DELETE", "/api/v1/permissions/999999"),
    ):
        body = (await client.request(method, path, json={}, headers=headers)).json()
        assert body["code"] == 403, (method, path)


@pytest.mark.asyncio
async def test_admin_cannot_delete_own_account(client, seed_rbac, auth_headers, db):
    """防自删：admin 删除自己 → code 400 且账号仍在"""
    from sqlalchemy import select

    from src.modules.user.model import User

    admin_id = seed_rbac["admin"]["user"].id
    headers = await auth_headers(client, seed_rbac, "admin")
    body = (await client.delete(f"/api/v1/users/{admin_id}", headers=headers)).json()
    assert body["code"] == 400 and "自己" in body["message"]
    assert await db.scalar(select(User).where(User.id == admin_id)) is not None


@pytest.mark.asyncio
async def test_admin_can_delete_another_user(client, seed_rbac, auth_headers, db):
    """admin 删除他人 → 200，且记录被删除"""
    from sqlalchemy import select

    from src.modules.user.model import User

    victim_id = seed_rbac["viewer"]["user"].id
    headers = await auth_headers(client, seed_rbac, "admin")
    body = (await client.delete(f"/api/v1/users/{victim_id}", headers=headers)).json()
    assert body["code"] == 200
    assert await db.scalar(select(User).where(User.id == victim_id)) is None
