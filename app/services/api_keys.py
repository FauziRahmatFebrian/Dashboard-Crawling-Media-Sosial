import datetime
import secrets

from sqlalchemy.orm import Session

from app.auth import hash_key
from app.models import ApiKey


def create_api_key(db: Session, label: str | None) -> tuple[ApiKey, str]:
    raw_key = f"sk_{secrets.token_urlsafe(32)}"
    record = ApiKey(
        label=label,
        key_hash=hash_key(raw_key),
        prefix=raw_key[:10],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record, raw_key


def list_api_keys(db: Session) -> list[ApiKey]:
    return db.query(ApiKey).order_by(ApiKey.id.desc()).all()


def get_api_key(db: Session, key_id: int) -> ApiKey | None:
    return db.query(ApiKey).filter(ApiKey.id == key_id).first()


def revoke_api_key(db: Session, key_id: int) -> ApiKey | None:
    record = get_api_key(db, key_id)
    if not record:
        return None
    if record.is_active:
        record.is_active = False
        record.revoked_at = datetime.datetime.utcnow()
        db.commit()
        db.refresh(record)
    return record


def delete_api_key(db: Session, key_id: int) -> bool:
    record = get_api_key(db, key_id)
    if not record:
        return False
    db.delete(record)
    db.commit()
    return True
