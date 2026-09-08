import datetime
import secrets

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import hash_key
from app.models import ApiKey


async def create_api_key(db: AsyncSession, label: str | None, api_key: str | None = None, context: str | None = None) -> tuple[ApiKey, str] | None:
    raw_key = api_key.strip() if api_key and api_key.strip() else f"sk_{secrets.token_urlsafe(32)}"

    if await get_api_key_by_value(db, raw_key):
        return None

    record = ApiKey(
        label=label,
        key_hash=hash_key(raw_key),
        prefix=raw_key[:10],
        context=context.strip() if context and context.strip() else None,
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


async def get_api_key_by_value(db: AsyncSession, raw_key: str) -> ApiKey | None:
    result = await db.execute(select(ApiKey).where(ApiKey.key_hash == hash_key(raw_key)))
    return result.scalar_one_or_none()


async def delete_api_key_by_value(db: AsyncSession, raw_key: str) -> bool:
    record = await get_api_key_by_value(db, raw_key)
    if not record:
        return False
    await db.delete(record)
    await db.commit()
    return True


async def revoke_api_key_by_value(db: AsyncSession, raw_key: str) -> ApiKey | None:
    record = await get_api_key_by_value(db, raw_key)
    if not record:
        return None
    if record.is_active:
        record.is_active = False
        record.revoked_at = datetime.datetime.utcnow()
        await db.commit()
        await db.refresh(record)
    return record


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
