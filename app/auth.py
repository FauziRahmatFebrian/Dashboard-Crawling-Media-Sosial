import datetime
import hashlib

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db
from app.models import ApiKey

_bearer_scheme = HTTPBearer(auto_error=False)
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def require_generate_secret(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> bool:
    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials.strip()
    else:
        auth = request.headers.get("authorization")
        if auth and auth.lower().startswith("bearer "):
            token = auth[7:].strip()
        elif request.headers.get("x-api-key"):
            token = request.headers.get("x-api-key").strip()

    if not token or token != settings.generate_key_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing secret key (Authorization: Bearer required)",
        )
    return True


def _get_api_key_from_header(api_key: str | None, request: Request) -> str | None:
    if api_key and api_key.strip():
        return api_key.strip()
    # Hanya periksa header x-api-key (case-insensitive)
    for h in ("x-api-key", "X-API-Key", "X-Api-Key", "x_api_key"):
        val = request.headers.get(h)
        if val and val.strip():
            return val.strip()
    return None


async def require_api_key(
    request: Request,
    api_key: str | None = Security(_api_key_header),
    db: AsyncSession = Depends(get_db),
) -> ApiKey:
    token = _get_api_key_from_header(api_key, request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-API-Key header",
        )

    result = await db.execute(select(ApiKey).where(ApiKey.key_hash == hash_key(token)))
    record = result.scalar_one_or_none()
    if not record or not record.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key",
        )

    record.last_used_at = datetime.datetime.utcnow()
    await db.commit()
    return record
