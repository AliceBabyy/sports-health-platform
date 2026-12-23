"""统一文件模块出参模型。"""
from pydantic import BaseModel


class FileOut(BaseModel):
    """上传成功返回的文件描述；url / thumb_url 为站内相对地址，不含存储 key 与域名。"""

    id: int
    purpose: str
    url: str
    thumb_url: str
    width: int
    height: int
    size_bytes: int
    created_at: str


class FileDeleteOut(BaseModel):
    ok: bool
    deleted_id: int