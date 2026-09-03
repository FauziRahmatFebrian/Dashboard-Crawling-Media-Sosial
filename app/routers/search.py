import json
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_api_key
from app.db import get_db
from app.models import ApiKey, SearchLog
from app.schemas import SearchGoogleRequest, SearchResultItem
from app.services import blocked_ips as blocked_ips_service
from app.services import google_search_provider
from app.services import search_provider
from app.services import settings as settings_service
from app.services.client_ip import get_client_ip
from app.services.rate_limiter import check_rate_limit

router = APIRouter(tags=["search"])

PROVIDERS = {"serper": search_provider, "google": google_search_provider}


async def _log(db: AsyncSession, *, query: str, status: str, duration: float, provider: str, num: int, country: str,
               language: str, page: int, ip: str, api_key_id: int | None, context: str | None = None,
               search_token_id: int | None = None, google_token_id: int | None = None, result: list | None = None,
               error_message: str | None = None) -> None:
    log = SearchLog(
        query=query,
        context=context,
        status=status,
        duration_seconds=duration,
        provider=provider,
        num=num,
        country=country,
        language=language,
        page=page,
        result=json.dumps(result) if result is not None else None,
        error_message=error_message,
        api_key_id=api_key_id,
        search_token_id=search_token_id,
        google_token_id=google_token_id,
        source="api",
        ip_address=ip,
    )
    db.add(log)
    await db.commit()


@router.post("/search-google", response_model=list[SearchResultItem])
async def search_google(
    request: Request,
    payload: SearchGoogleRequest,
    api_key: ApiKey = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
):
    ip = get_client_ip(request)
    provider_name = payload.provider.strip().lower() if payload.provider else "serper"
    provider_module = PROVIDERS.get(provider_name)
    if not provider_module:
        raise HTTPException(status_code=400, detail="Invalid provider: must be 'google' or 'serper'")

    def token_kwargs(token_id):
        return {"google_token_id": token_id} if provider_name == "google" else {"search_token_id": token_id}

    if await blocked_ips_service.is_blocked(db, ip):
        await _log(db, query=payload.query, context=payload.context, status="blocked", duration=0, provider=provider_name, num=payload.num,
                   country=payload.country, language=payload.language, page=payload.page, ip=ip,
                   api_key_id=api_key.id, error_message="IP blocked by admin")
        raise HTTPException(status_code=403, detail="Access denied: your IP is blocked")

    site = await settings_service.get_settings(db)
    if not check_rate_limit(f"apikey:{api_key.id}:search", site.scrape_rate_limit_per_minute):
        await _log(db, query=payload.query, context=payload.context, status="rate_limited", duration=0, provider=provider_name, num=payload.num,
                   country=payload.country, language=payload.language, page=payload.page, ip=ip,
                   api_key_id=api_key.id,
                   error_message=f"Exceeded limit of {site.scrape_rate_limit_per_minute} requests/minute")
        raise HTTPException(
            status_code=429,
            detail=f"Too many requests. Limit: {site.scrape_rate_limit_per_minute} requests/minute",
        )

    started = time.perf_counter()
    
    effective_query = payload.query
    if payload.context and payload.context.strip() and payload.context.strip() != "*":
        effective_query = f"{payload.query} {payload.context.strip()}"

    outcome = await provider_module.run_search(db, query=effective_query, num=payload.num, country=payload.country,
                                                language=payload.language, page=payload.page)
    duration = round(time.perf_counter() - started, 3)

    if not outcome["success"]:
        await _log(db, query=payload.query, context=payload.context, status="error", duration=duration, provider=provider_name,
                   num=payload.num, country=payload.country, language=payload.language, page=payload.page, ip=ip,
                   api_key_id=api_key.id, error_message=outcome.get("error"), **token_kwargs(outcome.get("token_id")))
        raise HTTPException(status_code=422, detail=outcome.get("error") or "Failed to fetch search results")

    await _log(db, query=payload.query, context=payload.context, status="success", duration=duration, provider=provider_name, num=payload.num,
               country=payload.country, language=payload.language, page=payload.page, ip=ip, api_key_id=api_key.id,
               result=outcome["results"], **token_kwargs(outcome.get("token_id")))

    return outcome["results"]
