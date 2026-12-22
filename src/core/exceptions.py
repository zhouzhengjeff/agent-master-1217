from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from loguru import logger
from starlette.exceptions import HTTPException as StarletteHTTPException

# 定义常用的错误码，错误消息
ERROR_CODE_400 = 400
ERROR_MSG_400 = "请求参数错误"

ERROR_CODE_404 = 404
ERROR_MSG_404 = "资源不存在"

ERROR_CODE_500 = 500
ERROR_MSG_500 = "服务器内部错误"

# 认证/授权错误码（RBAC 授权内核使用；401/403 经既有 handler 一律返回 HTTP 200 + 业务码）
ERROR_CODE_401 = 401
ERR_UNAUTHORIZED_MSG = "未登录或 token 已过期"
ERROR_CODE_403 = 403
ERR_FORBIDDEN_MSG = "无权限执行该操作"

ERR_PERM_NOT_FOUND = 40003
ERR_PERM_NOT_FOUND_MSG = "权限不存在"


class BizException(Exception):
    """业务异常"""
    def __init__(self, code: int = 400, message: str = "业务异常"):
        self.code = code
        self.message = message

def register_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(BizException)
    async def biz_exception_handler(request: Request, exc: BizException):
        return JSONResponse(
            status_code=200,
            content={"code": exc.code, "message": exc.message, "data": None},
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        """HTTPException 分流：仅把 401/403 转成 HTTP 200 + 业务码，其余保留原状态码。

        - 401（OAuth2PasswordBearer 缺 Bearer 等）→ HTTP 200 + code 401，与全站"HTTP 恒 200"约定一致；
        - 403 → HTTP 200 + code 403；
        - 404/405 等 → 原状态码原样返回，不能被伪装成 500（否则全站"路径不存在"都成服务器错误）。
        """
        if exc.status_code == 401:
            return JSONResponse(
                status_code=200,
                content={"code": ERROR_CODE_401, "message": ERR_UNAUTHORIZED_MSG, "data": None},
            )
        if exc.status_code == 403:
            return JSONResponse(
                status_code=200,
                content={"code": ERROR_CODE_403, "message": ERR_FORBIDDEN_MSG, "data": None},
            )
        logger.warning(f"HTTPException {exc.status_code}: {exc.detail}")
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.status_code, "message": str(exc.detail), "data": None},
        )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.exception(f"Unhandled exception: {exc}")
        return JSONResponse(
            status_code=500,
            content={"code": ERROR_CODE_500, "message": "服务器内部错误", "data": None},
        )