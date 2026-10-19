import datetime
import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.models import AdminUser, ApiKey, BlockedIp, GoogleSearchToken, Proxy, ScrapeLog, ScrapeSocialMediaLog, SearchContext, SearchLog, SerperToken, SocialMediaCookie
from app.services import admin_users as admin_users_service
from app.services import api_keys as api_keys_service
from app.services import blocked_ips as blocked_ips_service
from app.services import google_search_provider
from app.services import google_tokens as google_tokens_service
from app.services import proxies as proxy_service
from app.services import search_contexts as search_contexts_service
from app.services import search_provider
from app.services import serper_tokens as serper_tokens_service
from app.services import settings as settings_service
from app.services import social_cookies as cookie_service
from app.services.country_params import COUNTRY_PARAMS, DEFAULT_COUNTRY
from app.services.datatable import datatable_response, parse_datatable_params
from app.services.language_params import DEFAULT_LANGUAGE, LANGUAGE_PARAMS
from app.services.uploads import save_branding_upload
from app.session_auth import require_session_user, require_superadmin

router = APIRouter(prefix="/admin/data", tags=["admin-data"], dependencies=[Depends(require_session_user)])


def _iso(value: datetime.datetime | None) -> str | None:
    if not value:
        return None
    return value.isoformat() + ("Z" if value.tzinfo is None else "")


KEY_SORT_COLUMNS = ["id", "label", "prefix", "context", "is_active", "created_at", "last_used_at"]


@router.get("/keys")
async def keys_datatable(request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(ApiKey.label.ilike(like), ApiKey.prefix.ilike(like), ApiKey.context.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(ApiKey))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(ApiKey).where(*where))
    ).scalar_one()

    stmt = select(ApiKey).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(KEY_SORT_COLUMNS):
        col = getattr(ApiKey, KEY_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(ApiKey.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "label": r.label or "-",
            "prefix": r.prefix,
            "context": r.context or "-",
            "is_active": r.is_active,
            "created_at": _iso(r.created_at),
            "last_used_at": _iso(r.last_used_at),
            "revoked_at": _iso(r.revoked_at),
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/keys")
async def create_key(label: str = Form(""), context: str = Form(""), db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    record, raw_key = await api_keys_service.create_api_key(db, label.strip() or None, context=context.strip() or None)
    return {"id": record.id, "label": record.label, "context": record.context, "api_key": raw_key}


@router.post("/keys/{key_id}/revoke")
async def revoke_key(key_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    record = await api_keys_service.revoke_api_key(db, key_id)
    if not record:
        raise HTTPException(status_code=404, detail="Key not found")
    return {"ok": True}


@router.delete("/keys/{key_id}")
async def delete_key(key_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    if not await api_keys_service.delete_api_key(db, key_id):
        raise HTTPException(status_code=404, detail="Key not found")
    return {"ok": True}


@router.get("/keys/options")
async def keys_options(db: AsyncSession = Depends(get_db)):
    keys = await api_keys_service.list_api_keys(db)
    return [{"id": k.id, "label": k.label or k.prefix} for k in keys]


USER_SORT_COLUMNS = ["id", "email", "name", "is_active", "created_at", "last_login_at"]


@router.get("/users")
async def users_datatable(request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(AdminUser.email.ilike(like), AdminUser.name.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(AdminUser))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(AdminUser).where(*where))
    ).scalar_one()

    stmt = select(AdminUser).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(USER_SORT_COLUMNS):
        col = getattr(AdminUser, USER_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(AdminUser.id.asc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "email": r.email,
            "name": r.name or "-",
            "role": r.role,
            "is_active": r.is_active,
            "created_at": _iso(r.created_at),
            "last_login_at": _iso(r.last_login_at),
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/users")
async def create_user(
    email: str = Form(...),
    name: str = Form(""),
    password: str = Form(...),
    role: str = Form("admin"),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin),
):
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if role not in ("superadmin", "admin"):
        raise HTTPException(status_code=400, detail="Invalid role")
    if await admin_users_service.get_user_by_email(db, email):
        raise HTTPException(status_code=400, detail="Email already registered")
    record = await admin_users_service.create_user(db, email, name.strip() or None, password, role)
    return {"id": record.id, "email": record.email, "role": record.role}


@router.post("/users/{user_id}/toggle-active")
async def toggle_user_active(user_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    record, error = await admin_users_service.toggle_active(db, user_id)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return {"ok": True, "is_active": record.is_active}


@router.post("/users/{user_id}")
async def update_user(
    user_id: int,
    email: str = Form(...),
    name: str = Form(""),
    password: str = Form(""),
    role: str = Form(...),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin),
):
    record, error = await admin_users_service.update_user(
        db, user_id, email=email, name=name, password=password or None, role=role,
    )
    if error:
        raise HTTPException(status_code=400, detail=error)
    return {"id": record.id, "email": record.email, "name": record.name, "role": record.role}


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    ok, error = await admin_users_service.delete_user(db, user_id)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return {"ok": True}


LOG_SORT_COLUMNS = {0: "id", 1: "url", 2: "status", 3: "duration_seconds", 4: "source", 5: "ip_address", 7: "created_at"}


@router.get("/logs")
async def logs_datatable(request: Request, db: AsyncSession = Depends(get_db)):
    params = parse_datatable_params(request)
    qp = request.query_params
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(ScrapeLog.url.ilike(like), ScrapeLog.status.ilike(like)))

    date_from = (qp.get("date_from") or "").strip()
    date_to = (qp.get("date_to") or "").strip()
    if date_from:
        where.append(ScrapeLog.created_at >= datetime.datetime.combine(datetime.date.fromisoformat(date_from), datetime.time.min))
    if date_to:
        where.append(ScrapeLog.created_at <= datetime.datetime.combine(datetime.date.fromisoformat(date_to), datetime.time.max))

    api_key_id = (qp.get("api_key_id") or "").strip()
    if api_key_id.isdigit():
        where.append(ScrapeLog.api_key_id == int(api_key_id))

    records_total = (await db.execute(select(func.count()).select_from(ScrapeLog))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(ScrapeLog).where(*where))
    ).scalar_one()

    stmt = select(ScrapeLog).options(selectinload(ScrapeLog.api_key)).where(*where)
    col_name = LOG_SORT_COLUMNS.get(params["order_col_index"])
    if col_name:
        col = getattr(ScrapeLog, col_name)
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(ScrapeLog.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "url": r.url,
            "status": r.status,
            "duration_seconds": r.duration_seconds,
            "extraction_method": r.extraction_method or "-",
            "api_key_label": (r.api_key.label or r.api_key.prefix) if r.api_key else "-",
            "source": r.source,
            "ip_address": r.ip_address or "-",
            "created_at": _iso(r.created_at),
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.get("/logs/{log_id}")
async def log_detail(log_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(ScrapeLog).options(selectinload(ScrapeLog.api_key)).where(ScrapeLog.id == log_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Log not found")
    return {
        "id": record.id,
        "url": record.url,
        "status": record.status,
        "duration_seconds": record.duration_seconds,
        "extraction_method": record.extraction_method,
        "error_message": record.error_message,
        "api_key_label": (record.api_key.label or record.api_key.prefix) if record.api_key else None,
        "source": record.source,
        "ip_address": record.ip_address,
        "ip_blocked": await blocked_ips_service.is_blocked(db, record.ip_address) if record.ip_address else False,
        "result_title": record.result_title,
        "result_content": record.result_content,
        "result_published_at": record.result_published_at,
        "result_updated_at": record.result_updated_at,
        "created_at": _iso(record.created_at),
    }


@router.post("/logs/{log_id}/block-ip")
async def block_ip_from_log(log_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ScrapeLog).where(ScrapeLog.id == log_id))
    record = result.scalar_one_or_none()
    if not record or not record.ip_address:
        raise HTTPException(status_code=404, detail="No IP found on this log")
    await blocked_ips_service.block_ip(db, record.ip_address, reason=f"Blocked from log #{log_id}")
    return {"ok": True, "ip_address": record.ip_address}


@router.post("/settings")
async def update_site_settings(
    site_name: str = Form(""),
    scrape_rate_limit_per_minute: int = Form(30),
    default_search_provider: str = Form("serper"),
    logo: UploadFile | None = File(None),
    favicon: UploadFile | None = File(None),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin),
):
    logo_path = None
    favicon_path = None

    try:
        if logo is not None and logo.filename:
            logo_path = await save_branding_upload(logo, "logo")
        if favicon is not None and favicon.filename:
            favicon_path = await save_branding_upload(favicon, "favicon")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    record = await settings_service.update_settings(
        db,
        site_name=site_name or None,
        logo_path=logo_path,
        favicon_path=favicon_path,
        scrape_rate_limit_per_minute=scrape_rate_limit_per_minute,
        default_search_provider=default_search_provider,
    )
    return {
        "site_name": record.site_name,
        "logo_path": record.logo_path,
        "favicon_path": record.favicon_path,
        "scrape_rate_limit_per_minute": record.scrape_rate_limit_per_minute,
        "default_search_provider": record.default_search_provider,
    }


BLOCKED_IP_SORT_COLUMNS = ["id", "ip_address", "reason", "created_at"]


@router.get("/blocked-ips")
async def blocked_ips_datatable(request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(BlockedIp.ip_address.ilike(like), BlockedIp.reason.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(BlockedIp))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(BlockedIp).where(*where))
    ).scalar_one()

    stmt = select(BlockedIp).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(BLOCKED_IP_SORT_COLUMNS):
        col = getattr(BlockedIp, BLOCKED_IP_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(BlockedIp.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {"id": r.id, "ip_address": r.ip_address, "reason": r.reason or "-", "created_at": _iso(r.created_at)}
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/blocked-ips")
async def create_blocked_ip(ip_address: str = Form(...), reason: str = Form(""), db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    ip_address = ip_address.strip()
    if not ip_address:
        raise HTTPException(status_code=400, detail="IP address is required")
    record = await blocked_ips_service.block_ip(db, ip_address, reason.strip() or None)
    return {"id": record.id, "ip_address": record.ip_address}


@router.delete("/blocked-ips/{block_id}")
async def delete_blocked_ip(block_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    if not await blocked_ips_service.unblock_ip(db, block_id):
        raise HTTPException(status_code=404, detail="Not found")
    return {"ok": True}


@router.get("/dashboard/stats")
async def dashboard_stats(request: Request, db: AsyncSession = Depends(get_db)):
    qp = request.query_params
    date_to_str = qp.get("to") or datetime.date.today().isoformat()
    date_from_str = qp.get("from") or (datetime.date.today() - datetime.timedelta(days=13)).isoformat()

    range_end = datetime.date.fromisoformat(date_to_str)
    range_start = datetime.date.fromisoformat(date_from_str)
    if range_start > range_end:
        range_start, range_end = range_end, range_start

    where = (
        ScrapeLog.created_at >= datetime.datetime.combine(range_start, datetime.time.min),
        ScrapeLog.created_at <= datetime.datetime.combine(range_end, datetime.time.max),
    )

    total = (await db.execute(select(func.count()).select_from(ScrapeLog).where(*where))).scalar_one()
    success = (
        await db.execute(
            select(func.count()).select_from(ScrapeLog).where(*where, ScrapeLog.status == "success")
        )
    ).scalar_one()
    failure = (
        await db.execute(
            select(func.count())
            .select_from(ScrapeLog)
            .where(*where, ScrapeLog.status.in_(["error", "blocked", "rate_limited"]))
        )
    ).scalar_one()

    day_col = func.date(ScrapeLog.created_at)

    stmt = (
        select(
            day_col.label("day"),
            func.count(ScrapeLog.id).label("total"),
            func.sum(case((ScrapeLog.status == "success", 1), else_=0)).label("success"),
            func.sum(case((ScrapeLog.status != "success", 1), else_=0)).label("failure"),
        )
        .where(*where)
        .group_by(day_col)
        .order_by(day_col.asc())
    )
    rows = (await db.execute(stmt)).all()
    by_day = {str(r.day): {"total": int(r.total), "success": int(r.success or 0), "failure": int(r.failure or 0)} for r in rows}

    series = []
    current = range_start
    while current <= range_end:
        key = current.isoformat()
        stats = by_day.get(key, {"total": 0, "success": 0, "failure": 0})
        series.append({"date": key, **stats})
        current += datetime.timedelta(days=1)

    return {"total": total, "success": success, "failure": failure, "series": series}


@router.get("/dashboard/search-stats")
async def dashboard_search_stats(request: Request, db: AsyncSession = Depends(get_db)):
    qp = request.query_params
    date_to_str = qp.get("to") or datetime.date.today().isoformat()
    date_from_str = qp.get("from") or (datetime.date.today() - datetime.timedelta(days=13)).isoformat()

    range_end = datetime.date.fromisoformat(date_to_str)
    range_start = datetime.date.fromisoformat(date_from_str)
    if range_start > range_end:
        range_start, range_end = range_end, range_start

    where = (
        SearchLog.created_at >= datetime.datetime.combine(range_start, datetime.time.min),
        SearchLog.created_at <= datetime.datetime.combine(range_end, datetime.time.max),
    )

    total = (await db.execute(select(func.count()).select_from(SearchLog).where(*where))).scalar_one()
    success = (
        await db.execute(
            select(func.count()).select_from(SearchLog).where(*where, SearchLog.status == "success")
        )
    ).scalar_one()
    failure = (
        await db.execute(
            select(func.count())
            .select_from(SearchLog)
            .where(*where, SearchLog.status.in_(["error", "blocked", "rate_limited"]))
        )
    ).scalar_one()

    day_col = func.date(SearchLog.created_at)

    stmt = (
        select(
            day_col.label("day"),
            func.count(SearchLog.id).label("total"),
            func.sum(case((SearchLog.status == "success", 1), else_=0)).label("success"),
            func.sum(case((SearchLog.status != "success", 1), else_=0)).label("failure"),
        )
        .where(*where)
        .group_by(day_col)
        .order_by(day_col.asc())
    )
    rows = (await db.execute(stmt)).all()
    by_day = {str(r.day): {"total": int(r.total), "success": int(r.success or 0), "failure": int(r.failure or 0)} for r in rows}

    series = []
    current = range_start
    while current <= range_end:
        key = current.isoformat()
        stats = by_day.get(key, {"total": 0, "success": 0, "failure": 0})
        series.append({"date": key, **stats})
        current += datetime.timedelta(days=1)

    return {"total": total, "success": success, "failure": failure, "series": series}


@router.get("/dashboard/social-stats")
async def dashboard_social_stats(request: Request, db: AsyncSession = Depends(get_db)):
    qp = request.query_params
    date_to_str = qp.get("to") or datetime.date.today().isoformat()
    date_from_str = qp.get("from") or (datetime.date.today() - datetime.timedelta(days=13)).isoformat()

    range_end = datetime.date.fromisoformat(date_to_str)
    range_start = datetime.date.fromisoformat(date_from_str)
    if range_start > range_end:
        range_start, range_end = range_end, range_start

    where = (
        ScrapeSocialMediaLog.created_at >= datetime.datetime.combine(range_start, datetime.time.min),
        ScrapeSocialMediaLog.created_at <= datetime.datetime.combine(range_end, datetime.time.max),
    )

    total = (await db.execute(select(func.count()).select_from(ScrapeSocialMediaLog).where(*where))).scalar_one()
    success = (
        await db.execute(
            select(func.count()).select_from(ScrapeSocialMediaLog).where(*where, ScrapeSocialMediaLog.status == "success")
        )
    ).scalar_one()
    failure = (
        await db.execute(
            select(func.count())
            .select_from(ScrapeSocialMediaLog)
            .where(*where, ScrapeSocialMediaLog.status.in_(["error", "blocked", "rate_limited"]))
        )
    ).scalar_one()

    day_col = func.date(ScrapeSocialMediaLog.created_at)

    stmt = (
        select(
            day_col.label("day"),
            func.count(ScrapeSocialMediaLog.id).label("total"),
            func.sum(case((ScrapeSocialMediaLog.status == "success", 1), else_=0)).label("success"),
            func.sum(case((ScrapeSocialMediaLog.status != "success", 1), else_=0)).label("failure"),
        )
        .where(*where)
        .group_by(day_col)
        .order_by(day_col.asc())
    )
    rows = (await db.execute(stmt)).all()
    by_day = {str(r.day): {"total": int(r.total), "success": int(r.success or 0), "failure": int(r.failure or 0)} for r in rows}

    series = []
    current = range_start
    while current <= range_end:
        key = current.isoformat()
        stats = by_day.get(key, {"total": 0, "success": 0, "failure": 0})
        series.append({"date": key, **stats})
        current += datetime.timedelta(days=1)

    return {"total": total, "success": success, "failure": failure, "series": series}


@router.get("/search-countries")
async def search_countries():
    return [
        {"code": code, "name": params["name"], "is_default": code == DEFAULT_COUNTRY}
        for code, params in COUNTRY_PARAMS.items()
    ]


@router.get("/search-languages")
async def search_languages():
    return [
        {"code": code, "name": name, "is_default": code == DEFAULT_LANGUAGE}
        for code, name in sorted(LANGUAGE_PARAMS.items(), key=lambda item: item[1])
    ]


SERPER_TOKEN_SORT_COLUMNS = ["id", "label", "status", "is_active", "created_at", "last_used_at"]


@router.get("/serper-tokens")
async def serper_tokens_datatable(request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(SerperToken.label.ilike(like), SerperToken.status.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(SerperToken))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(SerperToken).where(*where))
    ).scalar_one()

    stmt = select(SerperToken).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(SERPER_TOKEN_SORT_COLUMNS):
        col = getattr(SerperToken, SERPER_TOKEN_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(SerperToken.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "label": r.label or "-",
            "token_preview": (r.token[:6] + "..." + r.token[-4:]) if len(r.token) > 12 else r.token,
            "status": r.status,
            "is_active": r.is_active,
            "created_at": _iso(r.created_at),
            "last_used_at": _iso(r.last_used_at),
            "last_response": r.last_response,
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/serper-tokens")
async def create_serper_token(token: str = Form(...), label: str = Form(""), db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    token = token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token is required")
    ok, detail = await search_provider.ping_token(token)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Token validation failed: {detail}")
    record = await serper_tokens_service.create_token(db, token, label.strip() or None)
    await serper_tokens_service.mark_token_result(db, record, status="active", response_snippet=detail)
    return {"id": record.id, "label": record.label}


@router.post("/serper-tokens/{token_id}/toggle-active")
async def toggle_serper_token(token_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    record = await serper_tokens_service.toggle_active(db, token_id)
    if not record:
        raise HTTPException(status_code=404, detail="Token not found")
    return {"ok": True, "is_active": record.is_active}


@router.delete("/serper-tokens/{token_id}")
async def delete_serper_token(token_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    if not await serper_tokens_service.delete_token(db, token_id):
        raise HTTPException(status_code=404, detail="Token not found")
    return {"ok": True}


GOOGLE_TOKEN_SORT_COLUMNS = ["id", "label", "status", "is_active", "created_at", "last_used_at"]


@router.get("/google-tokens")
async def google_tokens_datatable(request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(GoogleSearchToken.label.ilike(like), GoogleSearchToken.status.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(GoogleSearchToken))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(GoogleSearchToken).where(*where))
    ).scalar_one()

    stmt = select(GoogleSearchToken).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(GOOGLE_TOKEN_SORT_COLUMNS):
        col = getattr(GoogleSearchToken, GOOGLE_TOKEN_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(GoogleSearchToken.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "label": r.label or "-",
            "api_key_preview": (r.api_key[:6] + "..." + r.api_key[-4:]) if len(r.api_key) > 12 else r.api_key,
            "cx": r.cx,
            "status": r.status,
            "is_active": r.is_active,
            "created_at": _iso(r.created_at),
            "last_used_at": _iso(r.last_used_at),
            "last_response": r.last_response,
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/google-tokens")
async def create_google_token(
    api_key: str = Form(...),
    cx: str = Form(...),
    label: str = Form(""),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin),
):
    api_key = api_key.strip()
    cx = cx.strip()
    if not api_key or not cx:
        raise HTTPException(status_code=400, detail="API key and Search Engine ID (cx) are required")
    ok, detail = await google_search_provider.ping_credentials(api_key, cx)
    if not ok:
        raise HTTPException(status_code=400, detail=f"Credential validation failed: {detail}")
    record = await google_tokens_service.create_token(db, api_key, cx, label.strip() or None)
    await google_tokens_service.mark_token_result(db, record, status="active", response_snippet=detail)
    return {"id": record.id, "label": record.label}


@router.post("/google-tokens/{token_id}/toggle-active")
async def toggle_google_token(token_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    record = await google_tokens_service.toggle_active(db, token_id)
    if not record:
        raise HTTPException(status_code=404, detail="Token not found")
    return {"ok": True, "is_active": record.is_active}


@router.delete("/google-tokens/{token_id}")
async def delete_google_token(token_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    if not await google_tokens_service.delete_token(db, token_id):
        raise HTTPException(status_code=404, detail="Token not found")
    return {"ok": True}


SEARCH_LOG_SORT_COLUMNS = {0: "id", 1: "query", 2: "context", 3: "status", 4: "provider", 5: "duration_seconds", 6: "country", 8: "source", 9: "ip_address", 11: "created_at"}


@router.get("/search-logs")
async def search_logs_datatable(request: Request, db: AsyncSession = Depends(get_db)):
    params = parse_datatable_params(request)
    qp = request.query_params
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(SearchLog.query.ilike(like), SearchLog.status.ilike(like)))

    date_from = (qp.get("date_from") or "").strip()
    date_to = (qp.get("date_to") or "").strip()
    if date_from:
        where.append(SearchLog.created_at >= datetime.datetime.combine(datetime.date.fromisoformat(date_from), datetime.time.min))
    if date_to:
        where.append(SearchLog.created_at <= datetime.datetime.combine(datetime.date.fromisoformat(date_to), datetime.time.max))

    api_key_id = (qp.get("api_key_id") or "").strip()
    if api_key_id.isdigit():
        where.append(SearchLog.api_key_id == int(api_key_id))

    records_total = (await db.execute(select(func.count()).select_from(SearchLog))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(SearchLog).where(*where))
    ).scalar_one()

    stmt = select(SearchLog).options(selectinload(SearchLog.api_key), selectinload(SearchLog.search_token)).where(*where)
    col_name = SEARCH_LOG_SORT_COLUMNS.get(params["order_col_index"])
    if col_name:
        col = getattr(SearchLog, col_name)
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(SearchLog.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "query": r.query,
            "context": r.context or "-",
            "status": r.status,
            "provider": r.provider,
            "duration_seconds": r.duration_seconds,
            "country": r.country or "-",
            "num_results": len(_parse_result(r.result)) if r.status == "success" else 0,
            "api_key_label": (r.api_key.label or r.api_key.prefix) if r.api_key else "-",
            "source": r.source,
            "ip_address": r.ip_address or "-",
            "created_at": _iso(r.created_at),
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


def _parse_result(raw: str | None) -> list:
    if not raw:
        return []
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return []


@router.get("/search-logs/{log_id}")
async def search_log_detail(log_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(SearchLog)
        .options(selectinload(SearchLog.api_key), selectinload(SearchLog.search_token), selectinload(SearchLog.google_token))
        .where(SearchLog.id == log_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Log not found")
    token_label = None
    if record.provider == "google" and record.google_token:
        token_label = record.google_token.label or f"Token #{record.google_token.id}"
    elif record.search_token:
        token_label = record.search_token.label or f"Token #{record.search_token.id}"
    return {
        "id": record.id,
        "query": record.query,
        "context": record.context,
        "status": record.status,
        "provider": record.provider,
        "duration_seconds": record.duration_seconds,
        "country": record.country,
        "language": record.language,
        "num": record.num,
        "page": record.page,
        "error_message": record.error_message,
        "api_key_label": (record.api_key.label or record.api_key.prefix) if record.api_key else None,
        "search_token_label": token_label,
        "source": record.source,
        "ip_address": record.ip_address,
        "ip_blocked": await blocked_ips_service.is_blocked(db, record.ip_address) if record.ip_address else False,
        "result": _parse_result(record.result),
        "created_at": _iso(record.created_at),
    }


@router.post("/search-logs/{log_id}/block-ip")
async def block_ip_from_search_log(log_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(SearchLog).where(SearchLog.id == log_id))
    record = result.scalar_one_or_none()
    if not record or not record.ip_address:
        raise HTTPException(status_code=404, detail="No IP found on this log")
    await blocked_ips_service.block_ip(db, record.ip_address, reason=f"Blocked from search log #{log_id}")
    return {"ok": True, "ip_address": record.ip_address}


ROOT_DIR = Path(__file__).resolve().parent.parent.parent
COOKIES_DIR = ROOT_DIR / "cookies"

COOKIE_SORT_COLUMNS = ["id", "tipe", "file_path", "status", "created_at"]

@router.get("/social-cookies")
async def social_cookies_datatable(request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(SocialMediaCookie.tipe.ilike(like), SocialMediaCookie.status.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(SocialMediaCookie))).scalar_one()
    
    # Handle empty table properly
    if records_total == 0:
        return datatable_response(params["draw"], 0, 0, [])

    records_filtered = (
        await db.execute(select(func.count()).select_from(SocialMediaCookie).where(*where))
    ).scalar_one()

    stmt = select(SocialMediaCookie).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(COOKIE_SORT_COLUMNS):
        col = getattr(SocialMediaCookie, COOKIE_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(SocialMediaCookie.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "tipe": r.tipe,
            "file_path": r.file_path,
            "status": r.status,
            "created_at": _iso(r.created_at),
            "last_response": r.last_response,
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/social-cookies")
async def create_social_cookie(
    tipe: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin)
):
    fname = file.filename.lower()
    if not (fname.endswith(".txt") or fname.endswith(".json")):
        raise HTTPException(status_code=400, detail="File harus berekstensi .txt atau .json")
    
    COOKIES_DIR.mkdir(parents=True, exist_ok=True)
    
    ext = ".json" if fname.endswith(".json") else ".txt"
    safe_filename = f"{tipe.lower().replace(' ', '_')}_{int(datetime.datetime.now().timestamp())}{ext}"
    file_path = COOKIES_DIR / safe_filename
    relative_path = f"cookies/{safe_filename}"
    
    content = await file.read()
    file_path.write_bytes(content)

    await cookie_service.create_cookie(db, tipe=tipe, file_path=relative_path)
    return {"status": "success", "message": "Cookie berhasil ditambahkan"}


@router.post("/social-cookies/{cookie_id}/toggle")
async def toggle_social_cookie(
    cookie_id: int, 
    db: AsyncSession = Depends(get_db), 
    _su: AdminUser = Depends(require_superadmin)
):
    cookie = await cookie_service.get_cookie(db, cookie_id)
    if not cookie:
        raise HTTPException(status_code=404, detail="Cookie tidak ditemukan")
    
    cookie.status = "expired" if cookie.status == "active" else "active"
    if cookie.status == "active":
        cookie.last_response = f"Re-activated by admin at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    await db.commit()
    return {"status": "success", "new_status": cookie.status}


@router.delete("/social-cookies/{cookie_id}")
async def delete_social_cookie(cookie_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    cookie = await cookie_service.get_cookie(db, cookie_id)
    if cookie:
        file_path = ROOT_DIR / cookie.file_path
        if file_path.exists():
            os.remove(file_path)
            
    success = await cookie_service.delete_cookie(db, cookie_id)
    if not success:
        raise HTTPException(status_code=404, detail="Cookie tidak ditemukan")
    return {"ok": True}


# =====================================================================
# PROXIES ENDPOINTS
# =====================================================================

PROXY_SORT_COLUMNS = ["id", "provider", "proxy", "status", "created_at"]

@router.get("/proxies")
async def proxies_datatable(request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(Proxy.provider.ilike(like), Proxy.proxy.ilike(like), Proxy.status.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(Proxy))).scalar_one()
    
    if records_total == 0:
        return datatable_response(params["draw"], 0, 0, [])

    records_filtered = (
        await db.execute(select(func.count()).select_from(Proxy).where(*where))
    ).scalar_one()

    stmt = select(Proxy).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(PROXY_SORT_COLUMNS):
        col = getattr(Proxy, PROXY_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(Proxy.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "provider": r.provider,
            "proxy": r.proxy,
            "status": r.status,
            "created_at": _iso(r.created_at),
            "last_response": r.last_response,
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/proxies")
async def create_new_proxy(
    provider: str = Form(...),
    proxy: str = Form(...),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin)
):
    provider = provider.strip()
    proxy = proxy.strip()
    if not provider or not proxy:
        raise HTTPException(status_code=400, detail="Provider dan Proxy harus diisi")
    
    await proxy_service.create_proxy(db, provider=provider, proxy=proxy)
    return {"status": "success", "message": "Proxy berhasil ditambahkan"}


@router.delete("/proxies/{proxy_id}")
async def delete_existing_proxy(proxy_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)):
    success = await proxy_service.delete_proxy(db, proxy_id)
    if not success:
        raise HTTPException(status_code=404, detail="Proxy tidak ditemukan")
    return {"ok": True}

# =====================================================================
# SOCIAL MEDIA LOGS ENDPOINTS
# =====================================================================

SOCIAL_LOG_SORT_COLUMNS = {0: "id", 1: "platform", 2: "tipe", 3: "username", 4: "status", 5: "duration_seconds", 6: "source", 7: "ip_address", 8: "created_at"}

@router.get("/social-logs")
async def social_logs_datatable(request: Request, db: AsyncSession = Depends(get_db)):
    params = parse_datatable_params(request)
    qp = request.query_params
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(ScrapeSocialMediaLog.username.ilike(like), ScrapeSocialMediaLog.status.ilike(like)))

    date_from = (qp.get("date_from") or "").strip()
    date_to = (qp.get("date_to") or "").strip()
    if date_from:
        where.append(ScrapeSocialMediaLog.created_at >= datetime.datetime.combine(datetime.date.fromisoformat(date_from), datetime.time.min))
    if date_to:
        where.append(ScrapeSocialMediaLog.created_at <= datetime.datetime.combine(datetime.date.fromisoformat(date_to), datetime.time.max))

    api_key_id = (qp.get("api_key_id") or "").strip()
    if api_key_id.isdigit():
        where.append(ScrapeSocialMediaLog.api_key_id == int(api_key_id))
        
    platform_filter = (qp.get("platform") or "").strip()
    if platform_filter:
        where.append(ScrapeSocialMediaLog.platform == platform_filter)

    records_total = (await db.execute(select(func.count()).select_from(ScrapeSocialMediaLog))).scalar_one()
    
    if records_total == 0:
        return datatable_response(params["draw"], 0, 0, [])
        
    records_filtered = (
        await db.execute(select(func.count()).select_from(ScrapeSocialMediaLog).where(*where))
    ).scalar_one()

    stmt = select(ScrapeSocialMediaLog).options(selectinload(ScrapeSocialMediaLog.api_key)).where(*where)
    
    col_name = SOCIAL_LOG_SORT_COLUMNS.get(params["order_col_index"])
    if col_name:
        col = getattr(ScrapeSocialMediaLog, col_name)
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(ScrapeSocialMediaLog.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "platform": r.platform.capitalize(),
            "tipe": r.tipe.capitalize(),
            "username": r.username,
            "status": r.status,
            "duration_seconds": r.duration_seconds,
            "extraction_method": r.extraction_method or "-",
            "api_key_label": (r.api_key.label or r.api_key.prefix) if r.api_key else "-",
            "source": r.source,
            "ip_address": r.ip_address or "-",
            "created_at": _iso(r.created_at),
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)

@router.get("/social-logs/{log_id}")
async def social_log_detail(log_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(ScrapeSocialMediaLog).options(selectinload(ScrapeSocialMediaLog.api_key)).where(ScrapeSocialMediaLog.id == log_id)
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail="Log not found")
        
    parsed_json = None
    if record.result_json:
        try:
            parsed_json = json.loads(record.result_json)
        except:
            parsed_json = {"error": "Invalid JSON format in DB"}

    return {
        "id": record.id,
        "platform": record.platform.capitalize(),
        "tipe": record.tipe.capitalize(),
        "username": record.username,
        "limitCount": record.limit_count,
        "status": record.status,
        "duration_seconds": record.duration_seconds,
        "extraction_method": record.extraction_method,
        "error_message": record.error_message,
        "api_key_label": (record.api_key.label or record.api_key.prefix) if record.api_key else None,
        "source": record.source,
        "ip_address": record.ip_address,
        "ip_blocked": await blocked_ips_service.is_blocked(db, record.ip_address) if record.ip_address else False,
        "result_json": parsed_json,
        "created_at": _iso(record.created_at),
    }

@router.post("/social-logs/{log_id}/block-ip")
async def block_ip_from_social_log(log_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ScrapeSocialMediaLog).where(ScrapeSocialMediaLog.id == log_id))
    record = result.scalar_one_or_none()
    if not record or not record.ip_address:
        raise HTTPException(status_code=404, detail="No IP found on this log")
    await blocked_ips_service.block_ip(db, record.ip_address, reason=f"Blocked from social log #{log_id}")
    return {"ok": True, "ip_address": record.ip_address}


# =====================================================================
# CONTEXTS ENDPOINTS (MASTER DATA)
# =====================================================================

CONTEXT_SORT_COLUMNS = ["id", "name", "description", "is_active", "created_at"]


@router.get("/contexts")
async def contexts_datatable(
    request: Request, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)
):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(SearchContext.name.ilike(like), SearchContext.description.ilike(like)))

    records_total = (await db.execute(select(func.count()).select_from(SearchContext))).scalar_one()
    records_filtered = (
        await db.execute(select(func.count()).select_from(SearchContext).where(*where))
    ).scalar_one()

    stmt = select(SearchContext).where(*where)
    if params["order_col_index"] is not None and params["order_col_index"] < len(CONTEXT_SORT_COLUMNS):
        col = getattr(SearchContext, CONTEXT_SORT_COLUMNS[params["order_col_index"]])
        stmt = stmt.order_by(col.desc() if params["order_dir"] == "desc" else col.asc())
    else:
        stmt = stmt.order_by(SearchContext.id.desc())

    stmt = stmt.offset(params["start"]).limit(params["length"])
    rows = (await db.execute(stmt)).scalars().all()

    data = [
        {
            "id": r.id,
            "name": r.name,
            "description": r.description or "-",
            "is_active": r.is_active,
            "created_at": _iso(r.created_at),
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/contexts")
async def create_new_context(
    name: str = Form(...),
    description: str = Form(""),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin),
):
    clean_name = name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Nama context wajib diisi")

    existing = await search_contexts_service.get_context_by_name(db, clean_name)
    if existing:
        raise HTTPException(status_code=400, detail="Context dengan nama tersebut sudah ada")

    record = await search_contexts_service.create_context(db, clean_name, description.strip() or None)
    return {"id": record.id, "name": record.name, "description": record.description, "is_active": record.is_active}


@router.post("/contexts/{context_id}")
async def update_existing_context(
    context_id: int,
    name: str = Form(...),
    description: str = Form(""),
    is_active: bool = Form(True),
    db: AsyncSession = Depends(get_db),
    _su: AdminUser = Depends(require_superadmin),
):
    clean_name = name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Nama context wajib diisi")

    existing = await search_contexts_service.get_context_by_name(db, clean_name)
    if existing and existing.id != context_id:
        raise HTTPException(status_code=400, detail="Context dengan nama tersebut sudah digunakan")

    record = await search_contexts_service.update_context(
        db, context_id, clean_name, description.strip() or None, is_active=is_active
    )
    if not record:
        raise HTTPException(status_code=404, detail="Context tidak ditemukan")
    return {"id": record.id, "name": record.name, "description": record.description, "is_active": record.is_active}


@router.post("/contexts/{context_id}/toggle")
async def toggle_context_status(
    context_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)
):
    record = await search_contexts_service.toggle_context(db, context_id)
    if not record:
        raise HTTPException(status_code=404, detail="Context tidak ditemukan")
    return {"ok": True, "is_active": record.is_active}


@router.delete("/contexts/{context_id}")
async def delete_existing_context(
    context_id: int, db: AsyncSession = Depends(get_db), _su: AdminUser = Depends(require_superadmin)
):
    success = await search_contexts_service.delete_context(db, context_id)
    if not success:
        raise HTTPException(status_code=404, detail="Context tidak ditemukan")
    return {"ok": True}


@router.get("/contexts/options")
async def contexts_options(db: AsyncSession = Depends(get_db)):
    contexts = await search_contexts_service.list_contexts(db, active_only=True)
    return [{"id": c.id, "name": c.name, "description": c.description or ""} for c in contexts]