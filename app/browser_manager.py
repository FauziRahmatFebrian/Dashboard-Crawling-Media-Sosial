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
                # Previous browser (if any) crashed or was killed (e.g. OOM) —
                # its handle is dead even though the variable isn't None.
                # Discard it and relaunch, otherwise every request keeps
                # failing with "Target page, context or browser has been
                # closed" until the whole worker process is restarted.
                if _playwright is not None:
                    try:
                        await _playwright.stop()
                    except Exception:
                        pass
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
                        # Trim baseline memory footprint — meaningful on small,
                        # memory-constrained VPS boxes running one Chromium per
                        # worker process.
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
