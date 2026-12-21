"""内置知识库独立 API（前缀 /api/knowledge）。

不在 AdminGateMiddleware 的 /system、/api/system 前缀内，因此 router 级统一挂
``get_admin_user`` 依赖，普通用户访问一律 403。
"""
from __future__ import annotations

from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.deps import get_admin_user
from app.core.exceptions import AppError
from app.modules.knowledge import service
from app.modules.knowledge.chunking import (
    ALLOWED_SUFFIXES,
    MAX_UPLOAD_BYTES,
    decode_markdown_bytes,
)
from app.modules.knowledge.schemas import (
    DocumentCreateIn,
    DocumentUpdateIn,
    KnowledgeBaseCreateIn,
    KnowledgeBaseUpdateIn,
    SearchTestIn,
)
from database import get_db

router = APIRouter(
    prefix="/api/knowledge",
    tags=["knowledge"],
    dependencies=[Depends(get_admin_user)],
)


@router.get("/kbs")
def list_kbs(db: Session = Depends(get_db)):
    return {
        "list": service.list_kbs(db),
        "categories": service.page_context(db)["categories"],
        "embedding_enabled": service.embedding.is_enabled(),
    }


@router.post("/kbs", status_code=201)
def create_kb(payload: KnowledgeBaseCreateIn, db: Session = Depends(get_db)):
    return service.create_kb(db, payload.model_dump())


@router.get("/kbs/{kb_id}")
def get_kb(kb_id: int, db: Session = Depends(get_db)):
    return service.get_kb(db, kb_id)


@router.put("/kbs/{kb_id}")
def update_kb(kb_id: int, payload: KnowledgeBaseUpdateIn, db: Session = Depends(get_db)):
    return service.update_kb(db, kb_id, payload.model_dump(exclude_unset=True))


@router.delete("/kbs/{kb_id}")
def delete_kb(kb_id: int, db: Session = Depends(get_db)):
    return service.delete_kb(db, kb_id)


@router.get("/kbs/{kb_id}/documents")
def list_documents(kb_id: int, db: Session = Depends(get_db)):
    return {"list": service.list_documents(db, kb_id)}


@router.post("/kbs/{kb_id}/documents", status_code=201)
def create_document(kb_id: int, payload: DocumentCreateIn, db: Session = Depends(get_db)):
    return service.create_document(
        db, kb_id, title=payload.title, source=payload.source, content=payload.content
    )


def _safe_filename(filename: str | None) -> str:
    name = PurePosixPath(str(filename or "").replace("\\", "/")).name.strip()
    return name[:160] or "document.md"


@router.post("/kbs/{kb_id}/documents/upload", status_code=201)
async def upload_document(
    kb_id: int,
    file: UploadFile = File(...),
    title: str = Form(default=""),
    source: str = Form(default=""),
    db: Session = Depends(get_db),
):
    filename = _safe_filename(file.filename)
    if Path(filename).suffix.lower() not in ALLOWED_SUFFIXES:
        raise AppError(400, "只接受 Markdown 文档（.md / .markdown）")
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise AppError(400, f"文件不能超过 {MAX_UPLOAD_BYTES // 1024} KB")
    text = decode_markdown_bytes(raw)
    doc_title = (title or "").strip() or Path(filename).stem.strip() or filename
    doc_source = (source or "").strip() or filename
    return service.create_document(
        db, kb_id, title=doc_title, source=doc_source, content=text
    )


@router.get("/documents/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db)):
    return service.get_document(db, document_id)


@router.put("/documents/{document_id}")
def update_document(
    document_id: int, payload: DocumentUpdateIn, db: Session = Depends(get_db)
):
    return service.update_document(
        db,
        document_id,
        title=payload.title,
        source=payload.source,
        content=payload.content,
    )


@router.delete("/documents/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    return service.delete_document(db, document_id)


@router.get("/documents/{document_id}/chunks")
def list_document_chunks(document_id: int, db: Session = Depends(get_db)):
    return service.list_document_chunks(db, document_id)


@router.post("/kbs/{kb_id}/reindex")
def reindex_kb(kb_id: int, db: Session = Depends(get_db)):
    return service.reindex_kb(db, kb_id)


@router.post("/kbs/{kb_id}/search-test")
def search_test(kb_id: int, payload: SearchTestIn, db: Session = Depends(get_db)):
    return service.search_test(
        db, kb_id, payload.query, document_id=payload.document_id, limit=payload.limit
    )