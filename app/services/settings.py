from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SiteSetting

DEFAULT_SITE_NAME = "Crawl Odeva"


async def get_settings(db: AsyncSession) -> SiteSetting:
    result = await db.execute(select(SiteSetting).limit(1))
    record = result.scalar_one_or_none()
    if not record:
        record = SiteSetting(site_name=DEFAULT_SITE_NAME, default_search_provider="serper")
        db.add(record)
        await db.commit()
        await db.refresh(record)
    return record


async def update_settings(
    db: AsyncSession,
    site_name: str | None = None,
    logo_path: str | None = None,
    favicon_path: str | None = None,
    scrape_rate_limit_per_minute: int | None = None,
    default_search_provider: str | None = None,
) -> SiteSetting:
    record = await get_settings(db)
    if site_name is not None and site_name.strip():
        record.site_name = site_name.strip()
    if logo_path is not None:
        record.logo_path = logo_path
    if favicon_path is not None:
        record.favicon_path = favicon_path
    if scrape_rate_limit_per_minute is not None:
        record.scrape_rate_limit_per_minute = max(1, scrape_rate_limit_per_minute)
    if default_search_provider is not None and default_search_provider.strip():
        val = default_search_provider.strip().lower()
        if val in ("serper", "google"):
            record.default_search_provider = val
    await db.commit()
    await db.refresh(record)
    return record
