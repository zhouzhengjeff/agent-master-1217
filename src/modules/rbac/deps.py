"""RBAC 授权依赖工厂：`require_permission(code)`。

挂在业务路由上的两种形态（docs/design/plans/overview-plan.md §7.1）：

- 不需要当前用户：
  `@router.delete("...", dependencies=[Depends(require_permission("agent:delete"))])`
- 需要当前用户（记 created_by / 防自删）：
  `current_user: User = Depends(require_permission("knowledge:document:upload"))`

依赖链：`require_permission → get_current_user → get_db`。
权限每请求实时聚合（见 RbacService），不写进 JWT、不做登录快照、不做缓存。
越权一律 `BizException(code=403)` → HTTP 200 + `{"code":403,...}`。
"""

from collections.abc import Awaitable, Callable

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.deps import get_current_user
from src.core.exceptions import ERR_FORBIDDEN_MSG, ERROR_CODE_403, BizException
from src.infra.database import get_db
from src.modules.rbac.service import RbacService
from src.modules.user.model import User


def require_permission(code: str) -> Callable[..., Awaitable[User]]:
    """生成指定权限编码的校验依赖。

    Args:
        code: 权限编码（取自 src.modules.rbac.model.PERMISSION_CATALOG）。

    Returns:
        依赖函数：超管直接放行；非超管命中实时聚合权限集放行；否则抛
        `BizException(code=403)`。函数对象带 `_required_permission` 属性，
        供路由全覆盖守护测试识别每条路由实际要求的编码。
    """

    async def checker(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if await RbacService(db).user_has_permission(current_user, code):
            return current_user
        raise BizException(code=ERROR_CODE_403, message=ERR_FORBIDDEN_MSG)

    checker._required_permission = code
    return checker
