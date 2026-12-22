"""RBAC 授权的 HTTP 层：权限下发接口。

`GET /api/v1/auth/permissions` 只要求登录（无权限编码），
超管返回全量目录，非超管返回实时聚合结果，前端据此渲染菜单与按钮。
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.base_schema import ResponseSchema
from src.core.deps import get_current_user
from src.infra.database import get_db
from src.modules.rbac.schema import UserPermissionsRead
from src.modules.rbac.service import RbacService
from src.modules.user.model import User

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.get(
    "/permissions",
    response_model=ResponseSchema[UserPermissionsRead],
    summary="获取当前用户权限编码列表",
)
async def get_my_permissions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResponseSchema[UserPermissionsRead]:
    """下发当前用户的角色与权限编码（超管为全目录，按字典序排序保证稳定）"""
    payload = await RbacService(db).get_user_permissions(current_user)
    return ResponseSchema(data=payload)
