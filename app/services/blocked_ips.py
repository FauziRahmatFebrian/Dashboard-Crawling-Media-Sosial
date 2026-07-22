from sqlalchemy.orm import Session

from app.models import BlockedIp


def is_blocked(db: Session, ip_address: str) -> bool:
    if not ip_address:
        return False
    return db.query(BlockedIp).filter(BlockedIp.ip_address == ip_address).first() is not None


def list_blocked(db: Session) -> list[BlockedIp]:
    return db.query(BlockedIp).order_by(BlockedIp.id.desc()).all()


def block_ip(db: Session, ip_address: str, reason: str | None) -> BlockedIp:
    existing = db.query(BlockedIp).filter(BlockedIp.ip_address == ip_address).first()
    if existing:
        return existing
    record = BlockedIp(ip_address=ip_address, reason=reason or None)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def unblock_ip(db: Session, block_id: int) -> bool:
    record = db.query(BlockedIp).filter(BlockedIp.id == block_id).first()
    if not record:
        return False
    db.delete(record)
    db.commit()
    return True
