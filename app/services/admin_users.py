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


async def count_active_superadmins(db: AsyncSession, lock: bool = False) -> int:
    stmt = select(AdminUser.id).where(AdminUser.is_active.is_(True), AdminUser.role == "superadmin")
    if lock:
        stmt = stmt.with_for_update()
    result = await db.execute(stmt)
    return len(result.all())


async def create_user(db: AsyncSession, email: str, name: str | None, raw_password: str, role: str = "admin") -> AdminUser:
    record = AdminUser(
        email=email.strip().lower(),
        name=name,
        password_hash=hash_password(raw_password),
        role=role if role in ("superadmin", "admin") else "admin",
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


async def update_user(
    db: AsyncSession,
    user_id: int,
    email: str | None = None,
    name: str | None = None,
    password: str | None = None,
    role: str | None = None,
) -> tuple[AdminUser | None, str | None]:
    if role is not None and role not in ("superadmin", "admin"):
        return None, "Invalid role"

    result = await db.execute(select(AdminUser).where(AdminUser.id == user_id).with_for_update())
    record = result.scalar_one_or_none()
    if not record:
        await db.rollback()
        return None, "User not found"

    if email is not None:
        normalized_email = email.strip().lower()
        if not normalized_email:
            await db.rollback()
            return None, "Email is required"
        if normalized_email != record.email:
            existing = await get_user_by_email(db, normalized_email)
            if existing and existing.id != record.id:
                await db.rollback()
                return None, "Email already registered"
        record.email = normalized_email

    if name is not None:
        record.name = name.strip() or None

    if password:
        if len(password) < 8:
            await db.rollback()
            return None, "Password must be at least 8 characters"
        record.password_hash = hash_password(password)

    if role is not None and role != record.role:
        if record.role == "superadmin" and record.is_active:
            if await count_active_superadmins(db, lock=True) <= 1:
                await db.rollback()
                return None, "Cannot demote the last active superadmin"
        record.role = role

    await db.commit()
    await db.refresh(record)
    return record, None


async def toggle_active(db: AsyncSession, user_id: int) -> tuple[AdminUser | None, str | None]:
    result = await db.execute(select(AdminUser).where(AdminUser.id == user_id).with_for_update())
    record = result.scalar_one_or_none()
    if not record:
        await db.rollback()
        return None, "User not found"
    if record.is_active:
        if await count_active_users(db, lock=True) <= 1:
            await db.rollback()
            return None, "Cannot deactivate the last active admin"
        if record.role == "superadmin" and await count_active_superadmins(db, lock=True) <= 1:
            await db.rollback()
            return None, "Cannot deactivate the last active superadmin"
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
    if record.is_active:
        if await count_active_users(db, lock=True) <= 1:
            await db.rollback()
            return False, "Cannot delete the last active admin"
        if record.role == "superadmin" and await count_active_superadmins(db, lock=True) <= 1:
            await db.rollback()
            return False, "Cannot delete the last active superadmin"
    await db.delete(record)
    await db.commit()
    return True, None


async def mark_login(db: AsyncSession, user_id: int) -> None:
    record = await get_user(db, user_id)
    if record:
        record.last_login_at = datetime.datetime.utcnow()
        await db.commit()
