"""用户访问痕迹记录：写日志 helper 与页面访问中间件。

只记录与账号行为相关的轻量痕迹：
- POST /login 成功 / 失败 / 忘记：login、login_failed
- GET /logout：logout
- 已登录用户打开页面（GET，非 /api、非 /static、非 /file、非登录注册登出资源）：page

任何写入异常都只记日志，不阻塞业务响应。
"""
import logging

from fastapi import Request
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from app.modules.system.users.models import UserAccessLog

logger = logging.getLogger(__name__)

SKIP_PREFIXES = ("/api", "/static", "/file")
SKIP_PATHS = ("/login", "/register", "/logout", "/manifest.webmanifest", "/sw.js", "/favicon.ico")


def _client_ip(request: Request) -> str | None:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded[:64]
    return (request.client.host if request.client else None)


def record_access(
    db: Session,
    user_id: int,
    action: str,
    request: Request | None = None,
    method: str | None = None,
    path: str | None = None,
    query: str | None = None,
    status_code: int | None = None,
) -> None:
    """写入一条访问痕迹；失败只记日志不抛异常。"""
    try:
        row = UserAccessLog(
            user_id=user_id,
            action=action[:16],
            method=((method or (request.method if request else "GET")) or "GET")[:8],
            path=((path or (request.url.path if request else "")) or "")[:255],
            query=(query if query is not None else (
                (request.url.query if request else "") or ""
            ))[:255] or None,
            status_code=status_code,
            ip=_client_ip(request) if request else None,
            user_agent=((request.headers.get("user-agent") if request else "") or "")[:300] or None,
        )
        db.add(row)
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        logger.exception("写入用户访问痕迹失败 user_id=%s action=%s", user_id, action)


class AccessLogMiddleware(BaseHTTPMiddleware):
    """已登录用户的页面访问痕迹中间件；跳过 API、/file、静态资源与登录/登出路由。"""

    def __init__(self, app, session_factory):
        super().__init__(app)
        self.session_factory = session_factory

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        try:
            path = request.url.path
            if request.method == "GET" and not path.startswith(SKIP_PREFIXES) and path not in SKIP_PATHS:
                user_id = request.session.get("user_id")
                if user_id:
                    with self.session_factory() as db:
                        record_access(
                            db, int(user_id), "page", request=request,
                            method="GET", path=path,
                            query=request.url.query or None,
                            status_code=response.status_code,
                        )
        except Exception:
            logger.exception("记录页面访问痕迹失败 path=%s", request.url.path)
        return response