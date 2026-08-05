import datetime
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import hash_key
from app.models import ApiKey


async def create_api_key(db: AsyncSession, label: str | None) -> tuple[ApiKey, str]:
    raw_key = f"sk_{secrets.token_urlsafe(32)}"
    record = ApiKey(
        label=label,
        key_hash=hash_key(raw_key),
        prefix=raw_key[:10],
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record, raw_key


async def list_api_keys(db: AsyncSession) -> list[ApiKey]:
    result = await db.execute(select(ApiKey).order_by(ApiKey.id.desc()))
    return list(result.scalars().all())


async def get_api_key(db: AsyncSession, key_id: int) -> ApiKey | None:
    result = await db.execute(select(ApiKey).where(ApiKey.id == key_id))
    return result.scalar_one_or_none()


async def revoke_api_key(db: AsyncSession, key_id: int) -> ApiKey | None:
    record = await get_api_key(db, key_id)
    if not record:
        return None
    if record.is_active:
        record.is_active = False
        record.revoked_at = datetime.datetime.utcnow()
        await db.commit()
        await db.refresh(record)
    return record


async def delete_api_key(db: AsyncSession, key_id: int) -> bool:
    record = await get_api_key(db, key_id)
    if not record:
        return False
    await db.delete(record)
    await db.commit()
    return True
