import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AdminUser
from app.security import hash_password


async def list_users(db: AsyncSession) -> list[AdminUser]:
    result = await db.execute(select(AdminUser).order_by(AdminUser.id.asc()))
    return list(result.scalars().all())


async def get_user(db: AsyncSession, user_id: int) -> AdminUser | None:
    result = await db.execute(select(AdminUser).where(AdminUser.id == user_id))
    return result.scalar_one_or_none()


async def get_user_by_email(db: AsyncSession, email: str) -> AdminUser | None:
    result = await db.execute(select(AdminUser).where(AdminUser.email == email.strip().lower()))
    return result.scalar_one_or_none()


async def count_active_users(db: AsyncSession, lock: bool = False) -> int:
    stmt = select(AdminUser.id).where(AdminUser.is_active.is_(True))
    if lock:
        stmt = stmt.with_for_update()
    result = await db.execute(stmt)
    return len(result.all())


async def create_user(db: AsyncSession, email: str, name: str | None, raw_password: str) -> AdminUser:
    record = AdminUser(
        email=email.strip().lower(),
        name=name,
        password_hash=hash_password(raw_password),
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


async def set_password(db: AsyncSession, user_id: int, raw_password: str) -> AdminUser | None:
    record = await get_user(db, user_id)
    if not record:
        return None
    record.password_hash = hash_password(raw_password)
    await db.commit()
    await db.refresh(record)
    return record


async def toggle_active(db: AsyncSession, user_id: int) -> tuple[AdminUser | None, str | None]:
    result = await db.execute(select(AdminUser).where(AdminUser.id == user_id).with_for_update())
    record = result.scalar_one_or_none()
    if not record:
        await db.rollback()
        return None, "User not found"
    if record.is_active and await count_active_users(db, lock=True) <= 1:
        await db.rollback()
        return None, "Cannot deactivate the last active admin"
    record.is_active = not record.is_active
    await db.commit()
    await db.refresh(record)
    return record, None


async def delete_user(db: AsyncSession, user_id: int) -> tuple[bool, str | None]:
    result = await db.execute(select(AdminUser).where(AdminUser.id == user_id).with_for_update())
    record = result.scalar_one_or_none()
    if not record:
        await db.rollback()
        return False, "User not found"
    if record.is_active and await count_active_users(db, lock=True) <= 1:
        await db.rollback()
        return False, "Cannot delete the last active admin"
    await db.delete(record)
    await db.commit()
    return True, None


async def mark_login(db: AsyncSession, user_id: int) -> None:
    record = await get_user(db, user_id)
    if record:
        record.last_login_at = datetime.datetime.utcnow()
        await db.commit()
