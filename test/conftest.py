"""pytest 测试基建：内存 SQLite + RBAC 演示数据 + FastAPI httpx 客户端。

fixture 契约（permission-core-plan Task 2 / 派工契约 §2，消费方按名取用，签名不得变）：
- db_engine：持有 .engine（内存 SQLite + StaticPool，保证 :memory: 多连接共享同一库）
  与 .sessionmaker；已建好全部表（function scope：每个测试独立库，结束 dispose）
- db：由 db_engine.sessionmaker 派生的本测试 AsyncSession
- seed_rbac：灌入 56 权限 + 3 角色（admin/operator/viewer，权限集逐字照
  overview-plan.md §6 的编码字面量；3 演示用户密码 "123456"），返回
  {"admin": {"user": User, "role": Role}, "operator": {...}, "viewer": {...}}
- client：每个测试独立 app 实例 + 独立内存库；src.infra.database.get_db 已被覆盖为
  本测试的 db 会话；结束清空 dependency_overrides（engine 由 db_engine 负责 dispose）
- auth_headers：工厂 fixture，直接签发 JWT Authorization 头，
  调用形态 auth_headers(client, seed_rbac, username) -> dict[str, str]
  （username 取 admin | operator | viewer，即 seed_rbac 的键；不走 /auth/login，
  避免每个测试都要造验证码；需要 seed_rbac 之外的用户时在测试里就地 encode_jwt）

注：pytest-asyncio 无配置文件时为 strict 模式，异步 fixture 必须用
@pytest_asyncio.fixture（裸 @pytest.fixture 的异步生成器不会被 await）。

任务 C 只允许在本文件追加（append-only）：ROUTE_PERMISSIONS / PUBLIC_ROUTES 常量
与 perm_matrix fixture；本文件的五个 fixture 归任务 A 所有。
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import insert as sa_insert
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

# 建表前必须 import 全部 model 模块（照 alembic/env.py 的 import 列表），
# 否则 SQLAlchemy mapper 解析失败
import src.modules.user.model  # noqa: F401
import src.modules.permission.model  # noqa: F401
import src.modules.role.model  # noqa: F401
import src.modules.provider.model  # noqa: F401
import src.modules.model.model  # noqa: F401
import src.modules.prompt.model  # noqa: F401
import src.modules.knowledge.model  # noqa: F401
import src.modules.tool.model  # noqa: F401
import src.modules.agent.model  # noqa: F401

from src.core.base_model import Base
from src.infra.database import get_db
from src.main import create_app
from src.modules.permission.model import Permission
from src.modules.rbac.model import (
    ALL_PERMISSION_CODES,
    DEMO_ACCOUNTS as _DEMO_ACCOUNTS,
    PERMISSION_CATALOG,
    ROLE_DEFS as _ROLE_DEFS,
    ROLE_PERMISSION_CODES as _ROLE_PERMISSION_CODES,
)
from src.modules.role.model import Role, role_permissions, user_roles
from src.modules.user.model import User
from src.utils.jwt_utils import encode_jwt
from src.utils.password_utils import hash_password

# 权限目录、角色权限集、演示账号全部来自 src.modules.rbac.model（唯一来源，overview-plan R-7）：
# 测试基建不再自带第二份字面量，任何目录调整只需改 rbac/model.py。

# bcrypt 哈希进程内缓存：每次 hash_password 约 0.3s，整个 pytest 进程只算一次
_DEMO_PASSWORD_HASH: str | None = None


def _demo_password_hash() -> str:
    """返回演示密码 "123456" 的 bcrypt 哈希（进程内缓存）"""
    global _DEMO_PASSWORD_HASH
    if _DEMO_PASSWORD_HASH is None:
        _DEMO_PASSWORD_HASH = hash_password("123456")
    return _DEMO_PASSWORD_HASH


@dataclass
class InMemoryDB:
    """内存 SQLite 引擎持有者（function scope：每个测试一套独立库）"""
    engine: AsyncEngine
    sessionmaker: async_sessionmaker[AsyncSession]


@pytest_asyncio.fixture
async def db_engine() -> AsyncIterator[InMemoryDB]:
    """内存 SQLite：StaticPool 是 :memory: 在多连接下共享同一库的前提，必须带上"""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    try:
        yield InMemoryDB(engine=engine, sessionmaker=session_factory)
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db(db_engine: InMemoryDB) -> AsyncIterator[AsyncSession]:
    """本测试的独立 AsyncSession（由 db_engine.sessionmaker 派生）"""
    session = db_engine.sessionmaker()
    try:
        yield session
    finally:
        await session.close()


@pytest_asyncio.fixture
async def seed_rbac(db_engine: InMemoryDB) -> dict[str, dict]:
    """灌入演示 RBAC 数据：56 权限 + 3 角色（56/37/12）+ 3 演示用户"""
    async with db_engine.sessionmaker() as session:
        permissions = [
            Permission(code=code, name=name, description=description)
            for code, name, description in PERMISSION_CATALOG
        ]
        session.add_all(permissions)
        await session.flush()
        perm_ids = {p.code: p.id for p in permissions}

        roles: dict[str, Role] = {}
        for code, name, desc in _ROLE_DEFS:
            role = Role(code=code, name=name, description=desc)
            session.add(role)
            roles[code] = role
        await session.flush()

        role_perm_rows = [
            {"role_id": roles[role_code].id, "permission_id": perm_ids[perm_code]}
            for role_code, codes in _ROLE_PERMISSION_CODES.items()
            for perm_code in sorted(codes)
        ]
        await session.execute(sa_insert(role_permissions).values(role_perm_rows))

        password_hash = _demo_password_hash()
        users: dict[str, User] = {}
        for username, _password, email, _role_code, is_superuser in _DEMO_ACCOUNTS:
            user = User(
                username=username,
                email=email,
                hashed_password=password_hash,
                is_superuser=is_superuser,
            )
            session.add(user)
            users[username] = user
        await session.flush()

        user_role_rows = [
            {"user_id": users[username].id, "role_id": roles[role_code].id}
            for username, _password, _email, role_code, _is_superuser in _DEMO_ACCOUNTS
        ]
        await session.execute(sa_insert(user_roles).values(user_role_rows))
        await session.commit()

    return {
        role_code: {"user": users[username], "role": roles[role_code]}
        for username, _password, _email, role_code, _is_superuser in _DEMO_ACCOUNTS
    }


@pytest_asyncio.fixture
async def client(
    db: AsyncSession, seed_rbac: dict[str, dict]
) -> AsyncIterator[httpx.AsyncClient]:
    """本测试独立的 FastAPI app + httpx 客户端（不跑 lifespan）。

    ASGITransport 默认不触发 ASGI lifespan 事件，MinIO/fakeredis 因此不需要真实服务；
    get_db 覆盖为与本测试同一个 db 会话（提交语义照 src.infra.database.get_db）。
    seed_rbac 参数用于固定"先灌数据、后建客户端"的顺序。
    """
    app = create_app()

    async def _override_db() -> AsyncIterator[AsyncSession]:
        yield db
        try:
            await db.commit()
        except Exception:
            await db.rollback()
            raise

    app.dependency_overrides[get_db] = _override_db
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as async_client:
        try:
            yield async_client
        finally:
            app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_headers(
    client: httpx.AsyncClient, seed_rbac: dict[str, dict]
) -> Callable[[httpx.AsyncClient, dict[str, dict], str], Awaitable[dict[str, str]]]:
    """签发 Authorization 头的工厂：auth_headers(client, seed_rbac, username)。

    首参 _client 未参与签发，仅为锁定契约的 3 参调用形态。
    """

    async def _make_headers(
        _client: httpx.AsyncClient, seed: dict[str, dict], username: str
    ) -> dict[str, str]:
        user = seed[username]["user"]
        token = encode_jwt({"sub": str(user.id), "username": user.username})
        return {"Authorization": f"Bearer {token}"}

    return _make_headers


# ==================== 路由权限映射（api-permission-wiring 契约） ====================

# (method, full_path) -> 权限编码；None 表示"仅需登录，无权限编码"
# 74 键 = 72 个挂权限的业务路由 + 2 个仅需登录路由（/users/me、/auth/permissions）
ROUTE_PERMISSIONS: dict[tuple[str, str], str | None] = {
    # 用户（7 挂权限 + /me 仅需登录）
    ("POST", "/api/v1/users"): "system:user:create",
    ("GET", "/api/v1/users/search"): "system:user:list",
    ("GET", "/api/v1/users/me"): None,
    ("GET", "/api/v1/users/{user_id}"): "system:user:list",
    ("GET", "/api/v1/users"): "system:user:list",
    ("PUT", "/api/v1/users/{user_id}/roles"): "system:user:assign-role",
    ("GET", "/api/v1/users/{user_id}/roles"): "system:user:list",
    ("DELETE", "/api/v1/users/{user_id}"): "system:user:delete",
    # 权限下发
    ("GET", "/api/v1/auth/permissions"): None,
    # 权限（6）
    ("GET", "/api/v1/permissions/search"): "system:permission:list",
    ("GET", "/api/v1/permissions/{permission_id}"): "system:permission:list",
    ("GET", "/api/v1/permissions/"): "system:permission:list",
    ("POST", "/api/v1/permissions"): "system:permission:create",
    ("PUT", "/api/v1/permissions/{permission_id}"): "system:permission:update",
    ("DELETE", "/api/v1/permissions/{permission_id}"): "system:permission:delete",
    # 角色（7）
    ("GET", "/api/v1/roles/search"): "system:role:list",
    ("POST", "/api/v1/roles"): "system:role:create",
    ("GET", "/api/v1/roles/{role_id}"): "system:role:list",
    ("GET", "/api/v1/roles/"): "system:role:list",
    ("PUT", "/api/v1/roles/{role_id}"): "system:role:update",
    ("DELETE", "/api/v1/roles/{role_id}"): "system:role:delete",
    ("PUT", "/api/v1/roles/{role_id}/permissions"): "system:role:assign-permission",
    # 供应商（6）
    ("POST", "/api/v1/providers"): "provider:create",
    ("GET", "/api/v1/providers"): "provider:read",
    ("GET", "/api/v1/providers/{provider_id}"): "provider:read",
    ("PUT", "/api/v1/providers/{provider_id}"): "provider:update",
    ("DELETE", "/api/v1/providers/{provider_id}"): "provider:delete",
    ("POST", "/api/v1/providers/{provider_id}/test"): "provider:test",
    # 模型（5）
    ("POST", "/api/v1/models"): "model:create",
    ("GET", "/api/v1/models"): "model:read",
    ("GET", "/api/v1/models/{model_id}"): "model:read",
    ("PUT", "/api/v1/models/{model_id}"): "model:update",
    ("DELETE", "/api/v1/models/{model_id}"): "model:delete",
    # Prompt（8；版本列表并入 prompt:read）
    ("POST", "/api/v1/prompts"): "prompt:create",
    ("GET", "/api/v1/prompts"): "prompt:read",
    ("GET", "/api/v1/prompts/{prompt_id}"): "prompt:read",
    ("PUT", "/api/v1/prompts/{prompt_id}"): "prompt:update",
    ("DELETE", "/api/v1/prompts/{prompt_id}"): "prompt:delete",
    ("POST", "/api/v1/prompts/{prompt_id}/publish"): "prompt:publish",
    ("GET", "/api/v1/prompts/{prompt_id}/versions"): "prompt:read",
    ("POST", "/api/v1/prompts/{prompt_id}/rollback"): "prompt:rollback",
    # 知识库（15）
    ("POST", "/api/v1/knowledge-bases"): "knowledge:create",
    ("GET", "/api/v1/knowledge-bases"): "knowledge:read",
    ("GET", "/api/v1/knowledge-bases/{kb_id}"): "knowledge:read",
    ("PUT", "/api/v1/knowledge-bases/{kb_id}"): "knowledge:update",
    ("PUT", "/api/v1/knowledge-bases/{kb_id}/config"): "knowledge:config",
    ("DELETE", "/api/v1/knowledge-bases/{kb_id}"): "knowledge:delete",
    ("POST", "/api/v1/knowledge-bases/{kb_id}/documents"): "knowledge:document:upload",
    ("GET", "/api/v1/knowledge-bases/{kb_id}/documents"): "knowledge:document:read",
    ("DELETE", "/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}"): "knowledge:document:delete",
    ("POST", "/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}/retry"): "knowledge:document:retry",
    ("GET", "/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}/segments"): "knowledge:segment:read",
    ("GET", "/api/v1/knowledge-bases/{kb_id}/segments"): "knowledge:segment:read",
    ("PUT", "/api/v1/knowledge-bases/{kb_id}/segments/{seg_id}"): "knowledge:segment:update",
    ("DELETE", "/api/v1/knowledge-bases/{kb_id}/segments/{seg_id}"): "knowledge:segment:delete",
    ("POST", "/api/v1/knowledge-bases/{kb_id}/retrieval-test"): "knowledge:retrieval-test",
    # 工具（8；enable/disable 共用 tool:enable）
    ("POST", "/api/v1/tools"): "tool:create",
    ("GET", "/api/v1/tools"): "tool:read",
    ("GET", "/api/v1/tools/{tool_id}"): "tool:read",
    ("PUT", "/api/v1/tools/{tool_id}"): "tool:update",
    ("DELETE", "/api/v1/tools/{tool_id}"): "tool:delete",
    ("POST", "/api/v1/tools/{tool_id}/enable"): "tool:enable",
    ("POST", "/api/v1/tools/{tool_id}/disable"): "tool:enable",
    ("POST", "/api/v1/tools/{tool_id}/test"): "tool:test",
    # Agent（10；版本列表用独立 agent:version）
    ("POST", "/api/v1/agents"): "agent:create",
    ("GET", "/api/v1/agents"): "agent:read",
    ("GET", "/api/v1/agents/{agent_id}"): "agent:read",
    ("PUT", "/api/v1/agents/{agent_id}"): "agent:update",
    ("DELETE", "/api/v1/agents/{agent_id}"): "agent:delete",
    ("POST", "/api/v1/agents/{agent_id}/start"): "agent:run",
    ("POST", "/api/v1/agents/{agent_id}/stop"): "agent:run",
    ("POST", "/api/v1/agents/{agent_id}/publish"): "agent:publish",
    ("GET", "/api/v1/agents/{agent_id}/versions"): "agent:version",
    ("POST", "/api/v1/agents/{agent_id}/rollback"): "agent:rollback",
}

# 公开路由（无需登录）：登录接口与验证码接口
PUBLIC_ROUTES: set[tuple[str, str]] = {
    ("POST", "/api/v1/auth/login"),
    ("GET", "/api/v1/captcha"),
    ("POST", "/api/v1/captcha"),
}


@pytest_asyncio.fixture
async def perm_matrix(
    client: httpx.AsyncClient, seed_rbac: dict[str, dict], auth_headers
) -> Callable[..., Awaitable[None]]:
    """权限矩阵断言器：一次请求覆盖匿名 / viewer / operator / admin 四种身份。

    断言语义（api-permission-wiring 契约，唯一权威）：
    1. 匿名 → HTTP 200 + code 401；
    2. 允许的身份 → 业务码不属于 (401, 403)（422/404 等业务校验结果都算已过授权层）；
    3. 拒绝的身份 → code 403 且 message == "无权限执行该操作"。
    """

    async def _run(
        method: str,
        path: str,
        *,
        code: str,
        viewer_ok: bool,
        operator_ok: bool,
    ) -> None:
        anon = await client.request(method, path, json={})
        assert anon.status_code == 200, (method, path, anon.status_code)
        assert anon.json()["code"] == 401, (method, path, anon.json())

        for username, allowed in (
            ("viewer", viewer_ok),
            ("operator", operator_ok),
            ("admin", True),  # 超管恒放行
        ):
            headers = await auth_headers(client, seed_rbac, username)
            resp = await client.request(method, path, json={}, headers=headers)
            body = resp.json() if resp.headers.get("content-type", "").startswith(
                "application/json"
            ) else {}
            business_code = body.get("code")
            if allowed:
                assert business_code not in (401, 403, None) or resp.status_code == 422, (
                    f"{username} 应可通过 {code}: {method} {path} -> {resp.status_code} {body}"
                )
            else:
                assert business_code == 403, (
                    f"{username} 缺 {code} 应 403: {method} {path} -> {resp.status_code} {body}"
                )
                assert body["message"] == "无权限执行该操作"

    return _run

