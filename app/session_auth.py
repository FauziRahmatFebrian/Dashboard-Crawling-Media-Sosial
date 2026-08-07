from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import AdminUser


async def get_session_user(request: Request, db: AsyncSession = Depends(get_db)) -> AdminUser | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    result = await db.execute(select(AdminUser).where(AdminUser.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        return None
    return user


async def require_session_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AdminUser:
    user = await get_session_user(request, db)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")
    return user


async def require_superadmin(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AdminUser:
    user = await require_session_user(request, db)
    if user.role != "superadmin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Superadmin access required")
    return user
