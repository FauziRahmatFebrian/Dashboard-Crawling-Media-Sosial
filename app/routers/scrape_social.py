import asyncio
import time
import json
import traceback
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_api_key
from app.db import get_db
from app.models import ApiKey, ScrapeSocialMediaLog, SocialMediaCookie, Proxy
from app.services import blocked_ips as blocked_ips_service
from app.services import settings as settings_service
from app.services.client_ip import get_client_ip
from app.services.rate_limiter import check_rate_limit
from app.extractor.social_facebook import scrape_facebook_profile_sync

router = APIRouter(tags=["scrape-social-media"])

ROOT_DIR = Path(__file__).resolve().parent.parent.parent

class ScrapeSocialRequest(BaseModel):
    platform: str = "facebook" 
    tipe: str = "profile"
    username: str  

async def _log_social(db: AsyncSession, *, platform: str, tipe: str, username: str, status: str, duration: float, ip: str, 
                      api_key_id: int | None, extraction_method: str | None = None, error_message: str | None = None,
                      result_json: dict | None = None) -> None:
    log = ScrapeSocialMediaLog(
        platform=platform, 
        tipe=tipe,
        username=username,
        status=status,
        duration_seconds=duration,
        extraction_method=extraction_method,
        error_message=error_message,
        api_key_id=api_key_id,
        source="api/playground",
        ip_address=ip,
        result_json=json.dumps(result_json, ensure_ascii=False) if result_json else None,
    )
    db.add(log)
    await db.commit()

@router.post("/scrape-social-media")
async def scrape_social_media(
    request: Request,
    payload: ScrapeSocialRequest,
    api_key: ApiKey = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
):
    ip = get_client_ip(request)
    username = payload.username.strip()
    tipe = payload.tipe.strip()
    platform = payload.platform.strip().lower()

    try:
        if await blocked_ips_service.is_blocked(db, ip):
            await _log_social(db, platform=platform, tipe=tipe, username=username, status="blocked", duration=0, ip=ip, api_key_id=api_key.id, error_message="IP blocked by admin")
            raise HTTPException(status_code=403, detail="Access denied: your IP is blocked")

        site = await settings_service.get_settings(db)
        if not check_rate_limit(f"apikey:{api_key.id}", site.scrape_rate_limit_per_minute):
            await _log_social(db, platform=platform, tipe=tipe, username=username, status="rate_limited", duration=0, ip=ip, api_key_id=api_key.id, error_message="Rate limit exceeded")
            raise HTTPException(status_code=429, detail="Too many requests. Rate limit exceeded.")

        if tipe != "profile":
            raise HTTPException(status_code=400, detail="Currently, only 'profile' type is supported.")
            
        if platform != "facebook":
            raise HTTPException(status_code=400, detail=f"Scraping for platform '{platform}' is not supported yet. (Coming soon)")

        # Prepare target URL
        target_url = username if username.startswith("http") else f"https://www.facebook.com/{username}"

        # Get Cookie File from DB
        cookie_record = (await db.execute(select(SocialMediaCookie).where(
            SocialMediaCookie.tipe.ilike(f"%{platform}%"), 
            SocialMediaCookie.status == "active"
        ).order_by(SocialMediaCookie.id.desc()))).scalars().first()
        
        if not cookie_record:
            raise HTTPException(status_code=400, detail=f"No active {platform} cookie found in the system. Please upload one via the admin panel.")
        
        cookie_file_path = str(ROOT_DIR / cookie_record.file_path)

        proxy_records = (await db.execute(select(Proxy).where(Proxy.status == "active"))).scalars().all()
        proxies = []
        for p in proxy_records:
            parts = p.proxy.split(':')
            if len(parts) >= 4:
                proxies.append({
                    "id": p.id,
                    "server": f"http://{parts[0]}:{parts[1]}",
                    "username": ":".join(parts[2:-1]),
                    "password": parts[-1],
                })

        started = time.perf_counter()

        loop = asyncio.get_running_loop()
        profile_data, error = await loop.run_in_executor(
            None, scrape_facebook_profile_sync, target_url, cookie_file_path, proxies
        )

        duration = round(time.perf_counter() - started, 3)

        if error == "blocked_or_invalid_cookie":
            cookie_record.status = "expired"
            cookie_record.last_response = "Redirected to login page. Cookie is likely expired or blocked."
            await db.commit()

        if error or not profile_data:
            await _log_social(db, platform=platform, tipe=tipe, username=username, status="error", duration=duration, ip=ip, api_key_id=api_key.id, error_message=error, extraction_method="playwright")
            raise HTTPException(status_code=422, detail=f"Failed to fetch profile: {error}")

        await _log_social(
            db, platform=platform, tipe=tipe, username=username, status="success", duration=duration, ip=ip, 
            api_key_id=api_key.id, extraction_method="playwright", result_json=profile_data
        )
        
        cookie_record.last_response = f"Successfully scraped at {time.strftime('%Y-%m-%d %H:%M:%S')}"
        await db.commit()

        return {"status": "success", "data": profile_data}

    except HTTPException:
        raise
    except Exception as e:
        print("\n" + "="*60)
        print(" FATAL ERROR IN SOCIAL MEDIA ROUTER ")
        traceback.print_exc()
        print("="*60 + "\n")
        raise HTTPException(status_code=500, detail=f"System Error: {str(e)}")