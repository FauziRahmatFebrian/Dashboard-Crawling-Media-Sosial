from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import AdminUser
from app.security import verify_password
from app.services import admin_users as admin_users_service
from app.services import settings as settings_service
from app.session_auth import get_session_user

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def static_asset(path: str) -> str:
    """Versioned /static URL — appends the file's mtime so browsers fetch a
    fresh copy whenever it changes on deploy, instead of serving a stale
    cached CSS/JS file forever."""
    file_path = BASE_DIR / "static" / path
    try:
        version = int(file_path.stat().st_mtime)
    except OSError:
        version = 0
    return f"/static/{path}?v={version}"


templates.env.globals["static_asset"] = static_asset

router = APIRouter(prefix="/admin", tags=["admin-panel"])


async def render(request: Request, db: AsyncSession, name: str, user: AdminUser | None = None, **extra):
    context = {
        "site": await settings_service.get_settings(db),
        "user": user,
    }
    context.update(extra)
    return templates.TemplateResponse(request, name, context)


@router.get("/login")
async def login_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if user:
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/login.html")


@router.post("/login")
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    user = await admin_users_service.get_user_by_email(db, email)
    if not user or not user.is_active or not verify_password(password, user.password_hash):
        return await render(request, db, "admin/login.html", error="Invalid email or password")

    request.session["user_id"] = user.id
    await admin_users_service.mark_login(db, user.id)
    return RedirectResponse("/admin/dashboard", status_code=303)


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/admin/login", status_code=303)


@router.get("")
async def admin_root(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    return RedirectResponse("/admin/dashboard", status_code=303)


@router.get("/dashboard")
async def dashboard_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    return await render(request, db, "admin/dashboard.html", user=user, active_nav="dashboard")


@router.get("/playground")
async def playground_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    return await render(request, db, "admin/playground.html", user=user, active_nav="playground")


@router.get("/keys")
async def keys_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/keys.html", user=user, active_nav="keys")


@router.get("/users")
async def users_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/users.html", user=user, active_nav="users")


@router.get("/logs")
async def logs_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    return await render(request, db, "admin/logs.html", user=user, active_nav="logs")


@router.get("/blocked-ips")
async def blocked_ips_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/blocked_ips.html", user=user, active_nav="blocked_ips")


@router.get("/serper-tokens")
async def serper_tokens_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/serper_tokens.html", user=user, active_nav="serper_tokens")


@router.get("/google-tokens")
async def google_tokens_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/google_tokens.html", user=user, active_nav="google_tokens")


@router.get("/search-logs")
async def search_logs_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    return await render(request, db, "admin/search_logs.html", user=user, active_nav="search_logs")


@router.get("/settings")
async def settings_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/settings.html", user=user, active_nav="settings")

@router.get("/social-cookies")
async def social_cookies_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin": # Sesuaikan dengan hak akses yang kamu mau
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/social_cookies.html", user=user, active_nav="social_cookies")

@router.get("/proxies")
async def proxies_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/proxies.html", user=user, active_nav="proxies")

@router.get("/social-logs")
async def social_logs_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    return await render(request, db, "admin/social_logs.html", user=user, active_nav="social_logs")


@router.get("/contexts")
async def contexts_page(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_session_user(request, db)
    if not user:
        return RedirectResponse("/admin/login", status_code=303)
    if user.role != "superadmin":
        return RedirectResponse("/admin/dashboard", status_code=303)
    return await render(request, db, "admin/contexts.html", user=user, active_nav="contexts")