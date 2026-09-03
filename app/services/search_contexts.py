from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SearchContext


async def list_contexts(db: AsyncSession, active_only: bool = False) -> list[SearchContext]:
    stmt = select(SearchContext)
    if active_only:
        stmt = stmt.where(SearchContext.is_active == True)
    stmt = stmt.order_by(SearchContext.name.asc())
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_context(db: AsyncSession, context_id: int) -> SearchContext | None:
    result = await db.execute(select(SearchContext).where(SearchContext.id == context_id))
    return result.scalar_one_or_none()


async def get_context_by_name(db: AsyncSession, name: str) -> SearchContext | None:
    result = await db.execute(select(SearchContext).where(SearchContext.name == name))
    return result.scalar_one_or_none()


async def create_context(db: AsyncSession, name: str, description: str | None = None) -> SearchContext:
    record = SearchContext(name=name.strip(), description=description.strip() if description else None, is_active=True)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


async def update_context(
    db: AsyncSession, context_id: int, name: str, description: str | None = None, is_active: bool | None = None
) -> SearchContext | None:
    record = await get_context(db, context_id)
    if not record:
        return None
    record.name = name.strip()
    record.description = description.strip() if description else None
    if is_active is not None:
        record.is_active = is_active
    await db.commit()
    await db.refresh(record)
    return record


async def toggle_context(db: AsyncSession, context_id: int) -> SearchContext | None:
    record = await get_context(db, context_id)
    if not record:
        return None
    record.is_active = not record.is_active
    await db.commit()
    await db.refresh(record)
    return record


async def delete_context(db: AsyncSession, context_id: int) -> bool:
    record = await get_context(db, context_id)
    if not record:
        return False
    await db.delete(record)
    await db.commit()
    return True
