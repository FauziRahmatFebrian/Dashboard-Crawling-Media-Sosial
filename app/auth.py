import datetime
import hashlib

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db
from app.models import ApiKey

_bearer_scheme = HTTPBearer(auto_error=False)


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def require_generate_secret(credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme)) -> bool:
    if not credentials or credentials.credentials != settings.generate_key_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid secret key")
    return True


async def require_api_key(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> ApiKey:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Authorization Bearer token")

    result = await db.execute(select(ApiKey).where(ApiKey.key_hash == hash_key(credentials.credentials)))
    record = result.scalar_one_or_none()
    if not record or not record.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked API key")

    record.last_used_at = datetime.datetime.utcnow()
    await db.commit()
    return record
