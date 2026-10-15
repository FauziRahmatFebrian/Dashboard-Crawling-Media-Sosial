import asyncio

from playwright.async_api import async_playwright

from app.config import settings

_playwright = None
_browser = None
_lock = asyncio.Lock()


async def get_browser():
    global _playwright, _browser
    if _browser is None or not _browser.is_connected():
        async with _lock:
            if _browser is None or not _browser.is_connected():
                if _playwright is not None:
                    try:
                        await _playwright.stop()
                    except Exception:
                        pass
                import os
                os.makedirs("/tmp", exist_ok=True)
                _playwright = await async_playwright().start()
                _browser = await _playwright.chromium.launch(
                    headless=settings.playwright_headless,
                    args=[
                        "--disable-http2",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                        "--disable-extensions",
                        "--disable-background-networking",
                        "--disable-default-apps",
                        "--disable-sync",
                        "--no-first-run",
                        "--mute-audio",
                        "--metrics-recording-only",
                    ],
                )
    return _browser


async def close_browser():
    global _playwright, _browser
    if _browser is not None:
        await _browser.close()
        _browser = None
    if _playwright is not None:
        await _playwright.stop()
        _playwright = None
