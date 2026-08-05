import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db import get_db
from app.models import AdminUser, ApiKey, BlockedIp, ScrapeLog
from app.services import admin_users as admin_users_service
from app.services import api_keys as api_keys_service
from app.services import blocked_ips as blocked_ips_service
from app.services import settings as settings_service
from app.services.datatable import datatable_response, parse_datatable_params
from app.services.uploads import save_branding_upload
from app.session_auth import require_session_user

router = APIRouter(prefix="/admin/data", tags=["admin-data"], dependencies=[Depends(require_session_user)])


def _iso(value: datetime.datetime | None) -> str | None:
    if not value:
        return None
    return value.isoformat() + ("Z" if value.tzinfo is None else "")


KEY_SORT_COLUMNS = ["id", "label", "prefix", "is_active", "created_at", "last_used_at"]


@router.get("/keys")
async def keys_datatable(request: Request, db: AsyncSession = Depends(get_db)):
    params = parse_datatable_params(request)
    where = []

    if params["search_value"]:
        like = f"%{params['search_value']}%"
        where.append(or_(ApiKey.label.ilike(like), ApiKey.prefix.ilike(like)))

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
            "is_active": r.is_active,
            "created_at": _iso(r.created_at),
            "last_used_at": _iso(r.last_used_at),
            "revoked_at": _iso(r.revoked_at),
        }
        for r in rows
    ]
    return datatable_response(params["draw"], records_total, records_filtered, data)


@router.post("/keys")
async def create_key(label: str = Form(""), db: AsyncSession = Depends(get_db)):
    record, raw_key = await api_keys_service.create_api_key(db, label.strip() or None)
    return {"id": record.id, "label": record.label, "api_key": raw_key}


@router.post("/keys/{key_id}/revoke")
async def revoke_key(key_id: int, db: AsyncSession = Depends(get_db)):
    record = await api_keys_service.revoke_api_key(db, key_id)
    if not record:
        raise HTTPException(status_code=404, detail="Key not found")
    return {"ok": True}


@router.delete("/keys/{key_id}")
async def delete_key(key_id: int, db: AsyncSession = Depends(get_db)):
    if not await api_keys_service.delete_api_key(db, key_id):
        raise HTTPException(status_code=404, detail="Key not found")
    return {"ok": True}


@router.get("/keys/options")
async def keys_options(db: AsyncSession = Depends(get_db)):
    keys = await api_keys_service.list_api_keys(db)
    return [{"id": k.id, "label": k.label or k.prefix} for k in keys]


USER_SORT_COLUMNS = ["id", "email", "name", "is_active", "created_at", "last_login_at"]


@router.get("/users")
async def users_datatable(request: Request, db: AsyncSession = Depends(get_db)):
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
    db: AsyncSession = Depends(get_db),
):
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if await admin_users_service.get_user_by_email(db, email):
        raise HTTPException(status_code=400, detail="Email already registered")
    record = await admin_users_service.create_user(db, email, name.strip() or None, password)
    return {"id": record.id, "email": record.email}


@router.post("/users/{user_id}/toggle-active")
async def toggle_user_active(user_id: int, db: AsyncSession = Depends(get_db)):
    record, error = await admin_users_service.toggle_active(db, user_id)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return {"ok": True, "is_active": record.is_active}


@router.post("/users/{user_id}/reset-password")
async def reset_user_password(user_id: int, password: str = Form(...), db: AsyncSession = Depends(get_db)):
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    record = await admin_users_service.set_password(db, user_id, password)
    if not record:
        raise HTTPException(status_code=404, detail="User not found")
    return {"ok": True}


@router.delete("/users/{user_id}")
async def delete_user(user_id: int, db: AsyncSession = Depends(get_db)):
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
    logo: UploadFile | None = File(None),
    favicon: UploadFile | None = File(None),
    db: AsyncSession = Depends(get_db),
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
    )
    return {
        "site_name": record.site_name,
        "logo_path": record.logo_path,
        "favicon_path": record.favicon_path,
        "scrape_rate_limit_per_minute": record.scrape_rate_limit_per_minute,
    }


BLOCKED_IP_SORT_COLUMNS = ["id", "ip_address", "reason", "created_at"]


@router.get("/blocked-ips")
async def blocked_ips_datatable(request: Request, db: AsyncSession = Depends(get_db)):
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
async def create_blocked_ip(ip_address: str = Form(...), reason: str = Form(""), db: AsyncSession = Depends(get_db)):
    ip_address = ip_address.strip()
    if not ip_address:
        raise HTTPException(status_code=400, detail="IP address is required")
    record = await blocked_ips_service.block_ip(db, ip_address, reason.strip() or None)
    return {"id": record.id, "ip_address": record.ip_address}


@router.delete("/blocked-ips/{block_id}")
async def delete_blocked_ip(block_id: int, db: AsyncSession = Depends(get_db)):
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
