import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GoogleSearchToken


async def list_tokens(db: AsyncSession) -> list[GoogleSearchToken]:
    result = await db.execute(select(GoogleSearchToken).order_by(GoogleSearchToken.id.desc()))
    return list(result.scalars().all())


async def get_token(db: AsyncSession, token_id: int) -> GoogleSearchToken | None:
    result = await db.execute(select(GoogleSearchToken).where(GoogleSearchToken.id == token_id))
    return result.scalar_one_or_none()


async def create_token(db: AsyncSession, api_key: str, cx: str, label: str | None) -> GoogleSearchToken:
    record = GoogleSearchToken(api_key=api_key, cx=cx, label=label)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


async def toggle_active(db: AsyncSession, token_id: int) -> GoogleSearchToken | None:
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


async def get_usable_tokens(db: AsyncSession) -> list[GoogleSearchToken]:
    result = await db.execute(
        select(GoogleSearchToken)
        .where(GoogleSearchToken.is_active.is_(True))
        .where(GoogleSearchToken.status != "expired")
        .order_by(GoogleSearchToken.last_used_at.is_(None).desc(), GoogleSearchToken.last_used_at.asc())
    )
    return list(result.scalars().all())


async def mark_token_result(db: AsyncSession, token: GoogleSearchToken, *, status: str, response_snippet: str | None) -> None:
    token.status = status
    token.last_used_at = datetime.datetime.utcnow()
    token.last_response = (response_snippet or "")[:4000] or None
    await db.commit()
