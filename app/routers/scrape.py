import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth import require_api_key
from app.config import settings
from app.db import get_db
from app.extractor.base import extract
from app.models import ApiKey, ScrapeLog
from app.schemas import ScrapeRequest, ScrapeResponse
from app.services import blocked_ips as blocked_ips_service
from app.services import settings as settings_service
from app.services.client_ip import get_client_ip
from app.services.rate_limiter import check_rate_limit

router = APIRouter(tags=["scrape"])


def _log(db: Session, *, url: str, status: str, duration: float, ip: str, api_key_id: int | None,
         extraction_method: str | None = None, error_message: str | None = None,
         result: dict | None = None) -> None:
    log = ScrapeLog(
        url=url,
        status=status,
        duration_seconds=duration,
        extraction_method=extraction_method,
        error_message=error_message,
        api_key_id=api_key_id,
        source="api",
        ip_address=ip,
        result_title=((result or {}).get("title") or "")[:5000] or None,
        result_content=(result or {}).get("content"),
        result_published_at=(result or {}).get("published_at"),
        result_updated_at=(result or {}).get("updated_at"),
    )
    db.add(log)
    db.commit()


@router.post("/scrape", response_model=ScrapeResponse)
async def scrape(
    request: Request,
    payload: ScrapeRequest,
    api_key: ApiKey = Depends(require_api_key),
    db: Session = Depends(get_db),
):
    url = str(payload.url)
    ip = get_client_ip(request)

    if blocked_ips_service.is_blocked(db, ip):
        _log(db, url=url, status="blocked", duration=0, ip=ip, api_key_id=api_key.id,
             error_message="IP blocked by admin")
        raise HTTPException(status_code=403, detail="Access denied: your IP is blocked")

    site = settings_service.get_settings(db)
    if not check_rate_limit(f"apikey:{api_key.id}", site.scrape_rate_limit_per_minute):
        _log(db, url=url, status="rate_limited", duration=0, ip=ip, api_key_id=api_key.id,
             error_message=f"Exceeded limit of {site.scrape_rate_limit_per_minute} requests/minute")
        raise HTTPException(
            status_code=429,
            detail=f"Too many requests. Limit: {site.scrape_rate_limit_per_minute} requests/minute",
        )

    started = time.perf_counter()
    result = await extract(url, timeout=settings.request_timeout)
    duration = round(time.perf_counter() - started, 3)

    success = bool(result.get("success"))
    error_message = None if success else (result.get("error") or "Unknown error")[:4000]

    _log(
        db,
        url=url,
        status="success" if success else "error",
        duration=duration,
        ip=ip,
        api_key_id=api_key.id,
        extraction_method=result.get("extraction_method"),
        error_message=error_message,
        result=result,
    )

    if not success:
        # 422, not 500/502: the failure is with the target URL/site (blocked,
        # down, unreachable, etc), not with our own service — a 5xx here
        # would wrongly read as "our server is broken" to API callers.
        raise HTTPException(status_code=422, detail=result.get("error") or "Failed to fetch content")

    result.pop("success", None)
    result.pop("error", None)
    return result
