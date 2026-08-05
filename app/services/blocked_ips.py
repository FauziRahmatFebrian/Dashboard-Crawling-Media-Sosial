from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import BlockedIp


async def is_blocked(db: AsyncSession, ip_address: str) -> bool:
    if not ip_address:
        return False
    result = await db.execute(select(BlockedIp).where(BlockedIp.ip_address == ip_address))
    return result.scalar_one_or_none() is not None


async def list_blocked(db: AsyncSession) -> list[BlockedIp]:
    result = await db.execute(select(BlockedIp).order_by(BlockedIp.id.desc()))
    return list(result.scalars().all())


async def block_ip(db: AsyncSession, ip_address: str, reason: str | None) -> BlockedIp:
    result = await db.execute(select(BlockedIp).where(BlockedIp.ip_address == ip_address))
    existing = result.scalar_one_or_none()
    if existing:
        return existing
    record = BlockedIp(ip_address=ip_address, reason=reason or None)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


async def unblock_ip(db: AsyncSession, block_id: int) -> bool:
    result = await db.execute(select(BlockedIp).where(BlockedIp.id == block_id))
    record = result.scalar_one_or_none()
    if not record:
        return False
    await db.delete(record)
    await db.commit()
    return True
