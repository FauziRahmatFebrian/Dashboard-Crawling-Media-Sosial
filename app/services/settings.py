from sqlalchemy.orm import Session

from app.models import SiteSetting

DEFAULT_SITE_NAME = "Extract Content ABVC"


def get_settings(db: Session) -> SiteSetting:
    record = db.query(SiteSetting).first()
    if not record:
        record = SiteSetting(site_name=DEFAULT_SITE_NAME)
        db.add(record)
        db.commit()
        db.refresh(record)
    return record


def update_settings(
    db: Session,
    site_name: str | None = None,
    logo_path: str | None = None,
    favicon_path: str | None = None,
    scrape_rate_limit_per_minute: int | None = None,
) -> SiteSetting:
    record = get_settings(db)
    if site_name is not None and site_name.strip():
        record.site_name = site_name.strip()
    if logo_path is not None:
        record.logo_path = logo_path
    if favicon_path is not None:
        record.favicon_path = favicon_path
    if scrape_rate_limit_per_minute is not None:
        record.scrape_rate_limit_per_minute = max(1, scrape_rate_limit_per_minute)
    db.commit()
    db.refresh(record)
    return record
