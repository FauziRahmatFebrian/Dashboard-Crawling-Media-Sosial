import datetime

from sqlalchemy.orm import Session

from app.models import AdminUser
from app.security import hash_password


def list_users(db: Session) -> list[AdminUser]:
    return db.query(AdminUser).order_by(AdminUser.id.asc()).all()


def get_user(db: Session, user_id: int) -> AdminUser | None:
    return db.query(AdminUser).filter(AdminUser.id == user_id).first()


def get_user_by_email(db: Session, email: str) -> AdminUser | None:
    return db.query(AdminUser).filter(AdminUser.email == email.strip().lower()).first()


def count_active_users(db: Session, lock: bool = False) -> int:
    query = db.query(AdminUser).filter(AdminUser.is_active.is_(True))
    if lock:
        query = query.with_for_update()
    return query.count()


def create_user(db: Session, email: str, name: str | None, raw_password: str) -> AdminUser:
    record = AdminUser(
        email=email.strip().lower(),
        name=name,
        password_hash=hash_password(raw_password),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def set_password(db: Session, user_id: int, raw_password: str) -> AdminUser | None:
    record = get_user(db, user_id)
    if not record:
        return None
    record.password_hash = hash_password(raw_password)
    db.commit()
    db.refresh(record)
    return record


def toggle_active(db: Session, user_id: int) -> tuple[AdminUser | None, str | None]:
    record = db.query(AdminUser).filter(AdminUser.id == user_id).with_for_update().first()
    if not record:
        db.rollback()
        return None, "User not found"
    if record.is_active and count_active_users(db, lock=True) <= 1:
        db.rollback()
        return None, "Cannot deactivate the last active admin"
    record.is_active = not record.is_active
    db.commit()
    db.refresh(record)
    return record, None


def delete_user(db: Session, user_id: int) -> tuple[bool, str | None]:
    record = db.query(AdminUser).filter(AdminUser.id == user_id).with_for_update().first()
    if not record:
        db.rollback()
        return False, "User not found"
    if record.is_active and count_active_users(db, lock=True) <= 1:
        db.rollback()
        return False, "Cannot delete the last active admin"
    db.delete(record)
    db.commit()
    return True, None


def mark_login(db: Session, user_id: int) -> None:
    record = get_user(db, user_id)
    if record:
        record.last_login_at = datetime.datetime.utcnow()
        db.commit()
