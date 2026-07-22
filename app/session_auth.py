from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AdminUser


def get_session_user(request: Request, db: Session = Depends(get_db)) -> AdminUser | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    user = db.query(AdminUser).filter(AdminUser.id == user_id).first()
    if not user or not user.is_active:
        return None
    return user


def require_session_user(
    request: Request,
    db: Session = Depends(get_db),
) -> AdminUser:
    user = get_session_user(request, db)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Login required")
    return user
