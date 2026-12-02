"""随记页面路由：GET /notes（便签墙 + 笔记分页列表）。"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.templating import render_page
from app.modules.auth.models import User
from app.modules.notes import service
from app.modules.notes.models import NOTE_TYPE_LABELS
from database import get_db

router = APIRouter()

NOTES_PAGE_SIZE = 5


@router.get("/notes")
def notes_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stickies = service.list_stickies(db, user.id)
    notes = service.list_notes(db, user.id, 1, NOTES_PAGE_SIZE, "")
    return render_page(
        request,
        "notes/index.html",
        {
            "active": "notes",
            "init_stickies": stickies["list"],
            "init_stickies_total": stickies["total"],
            "init_notes": notes,
            "note_type_labels": NOTE_TYPE_LABELS,
            "notes_page_size": NOTES_PAGE_SIZE,
        },
    )
