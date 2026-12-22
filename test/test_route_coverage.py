"""路由全覆盖守护测试：防"漏挂权限"与"映射清单过期"。

三条断言：
1. `/api/v1` 下实际路由集合 == ROUTE_PERMISSIONS 键 ∪ PUBLIC_ROUTES（多挂/少挂/改路径都失败）；
2. 每条应挂权限的路由，其依赖树或端点参数上确实带着对应编码的 checker；
3. 只剩白名单与两条"仅需登录"路由是裸的。
"""

import inspect

from fastapi.routing import APIRoute

from test.conftest import PUBLIC_ROUTES, ROUTE_PERMISSIONS

from src.main import app

EXPECTED_API_V1 = set(ROUTE_PERMISSIONS) | PUBLIC_ROUTES


def _dep_code(dependency) -> str | None:
    """从 Depends 对象上取 checker 的 _required_permission"""
    fn = getattr(dependency, "dependency", None) or getattr(dependency, "call", None)
    return getattr(fn, "_required_permission", None)


def _declared_permission(route: APIRoute) -> str | None:
    # 形态 A：挂在装饰器 dependencies 上
    for dependency in route.dependencies:
        code = _dep_code(dependency)
        if code:
            return code
    # 形态 B：挂在端点参数默认值上（返回值注入）
    for parameter in inspect.signature(route.endpoint).parameters.values():
        code = _dep_code(parameter.default)
        if code:
            return code
    return None


def _api_routes() -> list[APIRoute]:
    return [
        route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1")
    ]


def test_api_v1_route_set_matches_the_map_exactly():
    actual = {(sorted(route.methods)[0], route.path) for route in _api_routes()}
    assert actual == EXPECTED_API_V1


def test_every_declared_route_carries_its_permission_checker():
    for route in _api_routes():
        key = (sorted(route.methods)[0], route.path)
        expected = ROUTE_PERMISSIONS.get(key)
        if expected is None:
            continue  # 白名单 / 仅需登录
        assert _declared_permission(route) == expected, key


def test_no_business_route_is_left_login_only():
    login_only = {
        (sorted(route.methods)[0], route.path)
        for route in _api_routes()
        if (sorted(route.methods)[0], route.path) not in ROUTE_PERMISSIONS
    }
    assert login_only == PUBLIC_ROUTES


def test_route_permissions_cover_all_56_codes_or_a_subset():
    """映射里的编码必须全部来自 56 条目录（防止手写拼错）"""
    from src.modules.rbac.model import ALL_PERMISSION_CODES

    used = {code for code in ROUTE_PERMISSIONS.values() if code}
    assert used <= ALL_PERMISSION_CODES
