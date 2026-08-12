from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import SocialMediaCookie

async def list_cookies(db: AsyncSession) -> list[SocialMediaCookie]:
    result = await db.execute(select(SocialMediaCookie).order_by(SocialMediaCookie.id.desc()))
    return list(result.scalars().all())

async def get_cookie(db: AsyncSession, cookie_id: int) -> SocialMediaCookie | None:
    result = await db.execute(select(SocialMediaCookie).where(SocialMediaCookie.id == cookie_id))
    return result.scalar_one_or_none()

async def create_cookie(db: AsyncSession, tipe: str, file_path: str) -> SocialMediaCookie:
    record = SocialMediaCookie(tipe=tipe, file_path=file_path, status="active")
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record

async def delete_cookie(db: AsyncSession, cookie_id: int) -> bool:
    record = await get_cookie(db, cookie_id)
    if not record:
        return False
    await db.delete(record)
    await db.commit()
    return True