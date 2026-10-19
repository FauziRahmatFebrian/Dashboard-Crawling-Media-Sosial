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
from app.extractor.social_x import scrape_x_profile_sync 
from app.extractor.social_instagram import scrape_instagram_profile_sync 
from app.extractor.social_linkedin import scrape_linkedin_profile_sync 
from app.extractor.social_tiktok import scrape_tiktok_profile_sync 

router = APIRouter(tags=["scrape-social-media"])

ROOT_DIR = Path(__file__).resolve().parent.parent.parent

class ScrapeSocialRequest(BaseModel):
    platform: str = "facebook" 
    tipe: str = "profile"
    username: str  
    limit_count: int | None = None  

async def _log_social(db: AsyncSession, *, platform: str, tipe: str, username: str, status: str, duration: float, ip: str, 
                      api_key_id: int | None, limit_count: int | None = None, extraction_method: str | None = None, error_message: str | None = None,
                      result_json: dict | None = None) -> None:
    log = ScrapeSocialMediaLog(
        platform=platform, 
        tipe=tipe,
        username=username,
        limit_count=limit_count, 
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
    tipe = payload.tipe.strip().lower()
    platform = payload.platform.strip().lower()
    limit_count = payload.limit_count

    try:
        if await blocked_ips_service.is_blocked(db, ip):
            await _log_social(db, platform=platform, tipe=tipe, username=username, status="blocked", duration=0, ip=ip, api_key_id=api_key.id, error_message="IP blocked by admin")
            raise HTTPException(status_code=403, detail="Access denied: your IP is blocked")

        site = await settings_service.get_settings(db)
        if not check_rate_limit(f"apikey:{api_key.id}", site.scrape_rate_limit_per_minute):
            await _log_social(db, platform=platform, tipe=tipe, username=username, status="rate_limited", duration=0, ip=ip, api_key_id=api_key.id, error_message="Rate limit exceeded")
            raise HTTPException(status_code=429, detail="Too many requests. Rate limit exceeded.")

        if platform not in ["facebook", "x", "instagram", "linkedin", "tiktok"]:
            raise HTTPException(status_code=400, detail=f"Scraping for platform '{platform}' is not supported yet. (Coming soon)")

        if platform == "facebook" and tipe not in ["profile", "friend", "posts", "posting", "post"]:
            raise HTTPException(status_code=400, detail="Facebook only supports 'profile', 'friend', and 'posts'.")
        if platform == "x" and tipe not in ["profile", "following", "followers", "posts"]:
            raise HTTPException(status_code=400, detail="X (Twitter) only supports 'profile', 'following', 'followers', and 'posts'.")
        if platform == "instagram" and tipe not in ["profile", "following", "followers", "posts"]:
            raise HTTPException(status_code=400, detail="Instagram currently only supports 'profile', 'following', 'followers', and 'posts'.")
        if platform == "tiktok" and tipe not in ["profile", "posts", "posting", "post", "post_detail", "detail"]:
            raise HTTPException(status_code=400, detail="TikTok supports 'profile', 'posts', and 'post_detail'.")
        linkedin_supported_types = [
            "profile",
            "posting", "posts", "activity", "all",
            "komentar", "comments", "comment",
            "video", "videos",
            "gambar", "images", "image", "photos",
            "article", "articles", "artikel",
            "newslater", "newsletter", "newsletters",
            "dokument", "documents", "document", "dokumen",
            "reaction", "reactions", "reaksi",
        ]
        if platform == "linkedin" and tipe not in linkedin_supported_types:
            raise HTTPException(
                status_code=400,
                detail=f"LinkedIn tipe '{tipe}' is not supported. Supported: profile, posting, komentar, video, gambar, article, newslater, dokument, reaction."
            )

        if (tipe in ["friend", "following", "followers", "posts", "activity", "posting"] or (platform == "linkedin" and tipe != "profile")) and not limit_count:
            limit_count = 50

        if username.startswith("http"):
            target_url = username
        else:
            username_clean = username.lstrip("@")
            if platform == "facebook":
                target_url = f"https://www.facebook.com/{username_clean}"
            elif platform == "x":
                target_url = f"https://x.com/{username_clean}"
            elif platform == "instagram":
                target_url = f"https://www.instagram.com/{username_clean}/"
            elif platform == "linkedin":
                if username_clean.startswith("in/") or username_clean.startswith("company/"):
                    target_url = f"https://www.linkedin.com/{username_clean}"
                else:
                    target_url = f"https://www.linkedin.com/in/{username_clean}"
            elif platform == "tiktok":
                target_url = f"https://www.tiktok.com/@{username_clean}"

        # =========================================================================
        # COOKIE POOL & AUTO-FAILOVER ROTATION
        # Retrieve all active cookies for this platform and rotate through them.
        # If a cookie is banned/expired/blocked, mark it and failover to the next.
        # =========================================================================
        cookie_records = (await db.execute(select(SocialMediaCookie).where(
            SocialMediaCookie.tipe.ilike(f"%{platform}%"), 
            SocialMediaCookie.status == "active"
        ).order_by(SocialMediaCookie.id.asc()))).scalars().all()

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

        import random
        candidates = random.sample(cookie_records, len(cookie_records)) if cookie_records else []
        if not candidates:
            # If no active cookies found, allow guest mode attempt
            candidates = [None]

        profile_data = None
        error = None
        successful_cookie = None

        for cand in candidates:
            cand_path = str(ROOT_DIR / cand.file_path) if cand else ""
            if cand and not (ROOT_DIR / cand.file_path).exists():
                cand.status = "expired"
                cand.last_response = "Cookie file not found on disk."
                await db.commit()
                continue

            if platform == "facebook":
                profile_data, error = await loop.run_in_executor(
                    None, scrape_facebook_profile_sync, target_url, cand_path, proxies, tipe, limit_count
                )
            elif platform == "x":
                profile_data, error = await loop.run_in_executor(
                    None, scrape_x_profile_sync, target_url, cand_path, proxies, tipe, limit_count
                )
            elif platform == "instagram":
                profile_data, error = await loop.run_in_executor(
                    None, scrape_instagram_profile_sync, target_url, cand_path, proxies, tipe, limit_count
                )
            elif platform == "linkedin":
                profile_data, error = await loop.run_in_executor(
                    None, scrape_linkedin_profile_sync, target_url, cand_path, proxies, tipe, limit_count
                )
            elif platform == "tiktok":
                profile_data, error = await loop.run_in_executor(
                    None, scrape_tiktok_profile_sync, target_url, cand_path, proxies, tipe, limit_count
                )

            timestamp_str = time.strftime('%Y-%m-%d %H:%M:%S')

            if profile_data:
                successful_cookie = cand
                if cand:
                    cand.last_response = f"Successfully scraped at {timestamp_str}"
                    await db.commit()
                break

            # Handle Cookie Expiration or Authwall
            err_lower = (error or "").lower()
            is_cookie_err = any(k in err_lower for k in [
                "blocked_or_invalid_cookie", "authwall", "checkpoint", 
                "redirected to login", "cookie error", "failed to load cookies",
                "err_too_many_redirects", "challenge"
            ])

            if cand and is_cookie_err:
                cand.status = "expired"
                cand.last_response = f"Failed/Expired at {timestamp_str}: {error}"
                await db.commit()
                # Failover to next cookie in pool
                continue

            # If it's a target-specific error (not_found, suspended, private), no need to burn other cookies
            if any(k in err_lower for k in ["not found", "not_found", "suspended", "does not exist", "doesn't exist"]):
                break

        duration = round(time.perf_counter() - started, 3)

        if proxy_records:
            for p_rec in proxy_records:
                if error:
                    p_rec.last_response = f"Result at {time.strftime('%Y-%m-%d %H:%M:%S')}: {error}"
                else:
                    p_rec.last_response = f"Successfully used at {time.strftime('%Y-%m-%d %H:%M:%S')}"
            await db.commit()

        if error or not profile_data:
            await _log_social(db, platform=platform, tipe=tipe, username=username, limit_count=limit_count, status="error", duration=duration, ip=ip, api_key_id=api_key.id, error_message=error, extraction_method="playwright")
            raise HTTPException(status_code=422, detail=f"Failed to fetch {platform} {tipe}: {error}")

        await _log_social(
            db, platform=platform, tipe=tipe, username=username, limit_count=limit_count, status="success", duration=duration, ip=ip, 
            api_key_id=api_key.id, extraction_method="playwright", result_json=profile_data
        )

        return {"status": "success", "data": profile_data}

    except HTTPException:
        raise
    except Exception as e:
        print("\n" + "="*60)
        print(" FATAL ERROR IN SOCIAL MEDIA ROUTER ")
        traceback.print_exc()
        print("="*60 + "\n")
        raise HTTPException(status_code=500, detail=f"System Error: {str(e)}")