import asyncio

from playwright.async_api import async_playwright

from app.config import settings

_playwright = None
_browser = None
_lock = asyncio.Lock()


async def get_browser():
    global _playwright, _browser
    if _browser is None:
        async with _lock:
            if _browser is None:
                _playwright = await async_playwright().start()
                _browser = await _playwright.chromium.launch(
                    headless=settings.playwright_headless,
                    args=[
                        # Some servers' HTTP/2 setups trip up headless Chromium's
                        # negotiation (net::ERR_HTTP2_PROTOCOL_ERROR). Forcing
                        # HTTP/1.1 sidesteps it; virtually every server still
                        # supports it fine.
                        "--disable-http2",
                        # /dev/shm is tiny on most VPS/containers (often 64MB) —
                        # media-heavy pages (Instagram, etc.) can overflow it and
                        # crash the renderer ("Target crashed"). /tmp is far
                        # larger and avoids this.
                        "--disable-dev-shm-usage",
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
