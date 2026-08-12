from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Proxy

async def list_proxies(db: AsyncSession) -> list[Proxy]:
    result = await db.execute(select(Proxy).order_by(Proxy.id.desc()))
    return list(result.scalars().all())

async def get_proxy(db: AsyncSession, proxy_id: int) -> Proxy | None:
    result = await db.execute(select(Proxy).where(Proxy.id == proxy_id))
    return result.scalar_one_or_none()

async def create_proxy(db: AsyncSession, provider: str, proxy: str) -> Proxy:
    record = Proxy(provider=provider, proxy=proxy, status="active")
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record

async def delete_proxy(db: AsyncSession, proxy_id: int) -> bool:
    record = await get_proxy(db, proxy_id)
    if not record:
        return False
    await db.delete(record)
    await db.commit()
    return True