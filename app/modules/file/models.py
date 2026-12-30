"""统一文件模块元数据表：只存文件描述，图片字节保存在存储目录（storage_key / thumb_key）。"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class FileRecord(Base):
    """用户上传文件元数据（图片经服务端统一重编码为 WebP 原图 + 缩略图两份）。"""

    __tablename__ = "files"
    __table_args__ = (
        Index("uq_files_storage_key", "storage_key", unique=True),
        Index("ix_files_user_created", "user_id", "created_at"),
        {"comment": "统一文件模块：用户上传文件元数据（原图与缩略图 key、尺寸、哈希）"},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, comment="主键")
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="上传用户 FK，删除账号时级联删除",
    )
    purpose: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="other",
        server_default="other",
        comment="用途：body_photo 身材照片 / diet_photo 饮食照片 / training_photo 训练照片 / exercise_photo 动作库图片 / avatar 头像 / chat_image 对话图片 / other 其他",
    )
    storage_key: Mapped[str] = mapped_column(
        String(160), nullable=False, comment="原图对象 key（YYYY/MM/<uuid>.webp）"
    )
    thumb_key: Mapped[str] = mapped_column(
        String(160),
        nullable=False,
        default="",
        server_default="",
        comment="缩略图对象 key（YYYY/MM/<uuid>-thumb.webp）",
    )
    mime: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="image/webp",
        server_default="image/webp",
        comment="MIME 类型（统一为 image/webp）",
    )
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, comment="原图字节数")
    width: Mapped[int] = mapped_column(Integer, nullable=False, comment="原图宽 px")
    height: Mapped[int] = mapped_column(Integer, nullable=False, comment="原图高 px")
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, comment="原图（WebP）内容 sha256")
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.now,
        server_default=func.now(),
        comment="上传时间",
    )