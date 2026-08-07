import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SerperToken


async def list_tokens(db: AsyncSession) -> list[SerperToken]:
    result = await db.execute(select(SerperToken).order_by(SerperToken.id.desc()))
    return list(result.scalars().all())


async def get_token(db: AsyncSession, token_id: int) -> SerperToken | None:
    result = await db.execute(select(SerperToken).where(SerperToken.id == token_id))
    return result.scalar_one_or_none()


async def create_token(db: AsyncSession, token: str, label: str | None) -> SerperToken:
    record = SerperToken(token=token, label=label)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


async def toggle_active(db: AsyncSession, token_id: int) -> SerperToken | None:
    record = await get_token(db, token_id)
    if not record:
        return None
    record.is_active = not record.is_active
    await db.commit()
    await db.refresh(record)
    return record


async def delete_token(db: AsyncSession, token_id: int) -> bool:
    record = await get_token(db, token_id)
    if not record:
        return False
    await db.delete(record)
    await db.commit()
    return True


async def get_usable_tokens(db: AsyncSession) -> list[SerperToken]:
    result = await db.execute(
        select(SerperToken)
        .where(SerperToken.is_active.is_(True))
        .where(SerperToken.status != "expired")
        .order_by(SerperToken.last_used_at.is_(None).desc(), SerperToken.last_used_at.asc())
    )
    return list(result.scalars().all())


async def mark_token_result(db: AsyncSession, token: SerperToken, *, status: str, response_snippet: str | None) -> None:
    token.status = status
    token.last_used_at = datetime.datetime.utcnow()
    token.last_response = (response_snippet or "")[:4000] or None
    await db.commit()
