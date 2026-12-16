"""用户访问/登录痕迹表：记录成功登录、失败登录、登出与页面访问。"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class UserAccessLog(Base):
    __tablename__ = "user_access_logs"
    __table_args__ = (
        Index("ix_user_access_logs_user_created", "user_id", "created_at"),
        Index("ix_user_access_logs_created", "created_at"),
        {"comment": "用户访问/登录痕迹（登录、失败登录、登出与页面访问）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="用户 FK，删除账号时级联删除",
    )
    action: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="动作：login 登录成功 / login_failed 登录失败 / logout 登出 / page 页面访问",
    )
    method: Mapped[str] = mapped_column(String(8), nullable=False, default="GET", comment="HTTP 方法")
    path: Mapped[str] = mapped_column(String(255), nullable=False, default="", comment="请求路径")
    query: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="查询字符串（可空，截断 255）")
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True, comment="响应状态码（登录失败记 401）")
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True, comment="客户端 IP（取 X-Forwarded-For 首个）")
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True, comment="User-Agent（截断 300）")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False, comment="发生时间",
    )