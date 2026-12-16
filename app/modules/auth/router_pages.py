"""认证页面路由：GET/POST /login、GET /register、POST /register、GET /logout。

身高不再属于 users（由 body_basic_records 记录），注册仅收集账号/昵称/性别/年龄。
"""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.templating import render_page
from app.modules.auth.models import User
from app.modules.auth.service import authenticate, create_user, restore_user
from app.modules.system.users.access_log import record_access
from database import get_db

router = APIRouter()


def _active_session(request: Request, db: Session) -> bool:
    user_id = request.session.get("user_id")
    if not user_id:
        return False
    user = db.get(User, user_id)
    if user is not None and user.status == "启用":
        return True
    request.session.clear()
    return False


@router.get("/login")
def login_page(request: Request, db: Session = Depends(get_db)):
    if _active_session(request, db):
        return RedirectResponse("/body", status_code=303)
    return render_page(request, "auth/login.html", {"active": "login"})


@router.post("/login")
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = authenticate(db, username.strip(), password)
    if user is None:
        failed_user = db.query(User).filter(User.username == username.strip()).first()
        if failed_user is not None:
            record_access(
                db, failed_user.id, "login_failed", request=request,
                method="POST", path="/login", status_code=401,
            )
        return render_page(
            request, "auth/login.html", {"active": "login", "error": "用户名或密码错误", "username": username}
        )
    request.session.clear()
    request.session["user_id"] = user.id
    record_access(
        db, user.id, "login", request=request,
        method="POST", path="/login", status_code=303,
    )
    return RedirectResponse("/body", status_code=303)


@router.get("/register")
def register_page(request: Request, db: Session = Depends(get_db)):
    if _active_session(request, db):
        return RedirectResponse("/body", status_code=303)
    return render_page(request, "auth/register.html", {"active": "register"})


@router.post("/register")
def register_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    display_name: str = Form(""),
    gender: str = Form(""),
    age: str = Form(""),
    restore_account: bool = Form(False),
    db: Session = Depends(get_db),
):
    username = username.strip()
    display_name = display_name.strip()
    if len(username) < 3 or len(username) > 32:
        return _register_error(request, "用户名长度需为 3~32 个字符", username, display_name, gender, age)
    if len(password) < 6:
        return _register_error(request, "密码长度至少 6 位", username, display_name, gender, age)
    existing = db.query(User).filter(User.username == username).first()
    if existing is not None:
        if restore_account and restore_user(db, existing, password):
            request.session.clear()
            request.session["user_id"] = existing.id
            return RedirectResponse("/profile", status_code=303)
        return _register_error(request, "用户名已存在；恢复停用账号请勾选恢复并输入原密码", username, display_name, gender, age)
    if not display_name:
        return _register_error(request, "请填写昵称", username, display_name, gender, age)

    age_val: int | None = None
    if age.strip():
        try:
            age_val = int(age.strip())
            if not (1 <= age_val <= 120):
                raise ValueError
        except ValueError:
            return _register_error(request, "年龄需为 1~120 的整数", username, display_name, gender, age)

    user = create_user(db, username, password, display_name, gender or None, age_val)
    request.session["user_id"] = user.id
    return RedirectResponse("/body", status_code=303)


def _register_error(request: Request, error: str, username: str, display_name: str, gender: str, age: str):
    return render_page(
        request,
        "auth/register.html",
        {
            "active": "register",
            "error": error,
            "username": username,
            "display_name": display_name,
            "gender": gender,
            "age": age,
        },
    )


@router.get("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    if user_id:
        record_access(
            db, int(user_id), "logout", request=request,
            method="GET", path="/logout", status_code=303,
        )
    request.session.clear()
    return RedirectResponse("/login", status_code=303)
