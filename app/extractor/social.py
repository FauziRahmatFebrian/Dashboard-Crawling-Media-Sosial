import os

from app.browser_manager import get_browser
from app.config import settings
from app.extractor.utils import clean_text, get_domain, normalize_date

SOCIAL_PLATFORMS = {
    "facebook.com": "facebook",
    "m.facebook.com": "facebook",
    "fb.watch": "facebook",
    "instagram.com": "instagram",
    "x.com": "twitter",
    "twitter.com": "twitter",
    "tiktok.com": "tiktok",
    "threads.net": "threads",
    "linkedin.com": "linkedin",
}

LOGIN_WALL_MARKERS = [
    "log in to facebook",
    "log into facebook",
    "you must log in",
    "login • instagram",
    "log in to continue",
    "sign up to see",
]

POST_TEXT_SELECTORS = {
    "facebook": ["div[data-ad-preview='message']", "div[data-testid='post_message']"],
    "instagram": ["h1"],
    "twitter": ["article div[data-testid='tweetText']"],
    "threads": ["div[data-pressable-container='true'] span"],
    "linkedin": ["div.feed-shared-update-v2__description"],
    "tiktok": ["span[data-e2e='browse-video-desc']"],
}

COOKIE_BUTTON_TEXTS = [
    "Allow all cookies",
    "Accept All",
    "Decline optional cookies",
    "Only allow essential cookies",
    "Tutup",
    "Close",
]

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def detect_platform(url: str):
    domain = get_domain(url)
    for key, platform in SOCIAL_PLATFORMS.items():
        if domain == key or domain.endswith("." + key):
            return platform
    return None


def _storage_state_path(platform: str):
    path = os.path.join(settings.cookies_dir, f"{platform}.json")
    return path if os.path.exists(path) else None


async def _dismiss_dialogs(page):
    for text in COOKIE_BUTTON_TEXTS:
        try:
            btn = page.get_by_text(text, exact=False)
            if await btn.count() > 0:
                await btn.first.click(timeout=1500)
        except Exception:
            continue


async def _get_meta_content(page, property_name: str):
    try:
        el = await page.query_selector(f"meta[property='{property_name}']")
        if el:
            return await el.get_attribute("content")
    except Exception:
        pass
    return None


async def extract_social(url: str, timeout_ms: int = 25000) -> dict:
    platform = detect_platform(url) or "generic-social"
    browser = await get_browser()
    storage_state = _storage_state_path(platform)

    context = await browser.new_context(
        storage_state=storage_state,
        user_agent=DEFAULT_USER_AGENT,
        viewport={"width": 1280, "height": 900},
        locale="id-ID",
    )
    page = await context.new_page()

    warning_parts = []
    if not storage_state:
        warning_parts.append(
            f"No saved login session for '{platform}'. Content that requires login "
            "may not be fully retrieved. Run scripts/save_login_session.py "
            f"{platform} to log in manually once and save the session."
        )

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        try:
            await page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass

        await _dismiss_dialogs(page)

        title = await _get_meta_content(page, "og:title")
        description = await _get_meta_content(page, "og:description")
        published_raw = await _get_meta_content(page, "article:published_time")

        body_text = ""
        for selector in POST_TEXT_SELECTORS.get(platform, []):
            try:
                el = await page.query_selector(selector)
                if el:
                    text = await el.inner_text()
                    if text and len(text.strip()) > len(body_text):
                        body_text = text
            except Exception:
                continue

        if not body_text:
            body_text = description or ""

        page_title_lower = (await page.title() or "").lower()
        html_lower = (await page.content()).lower()
        if any(marker in html_lower or marker in page_title_lower for marker in LOGIN_WALL_MARKERS):
            warning_parts.append("Page shows a login wall; results may be incomplete.")

        time_el = await page.query_selector("time[datetime]")
        time_attr = await time_el.get_attribute("datetime") if time_el else None

        published_at = normalize_date(published_raw or time_attr)

        return {
            "title": (title or "").strip() or None,
            "content": clean_text(body_text),
            "site_name": platform,
            "published_at": published_at,
            "updated_at": None,
            "extraction_method": f"playwright-{platform}",
            "warning": " ".join(warning_parts) or None,
        }
    finally:
        await context.close()
