import asyncio
import concurrent.futures
import glob
import json
import os
import shutil
import sys
import traceback
import httpx
import trafilatura
import nodriver as uc
from bs4 import BeautifulSoup
from readability import Document

from app.browser_manager import get_browser
from app.extractor.utils import clean_text, normalize_date

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

MIN_CONTENT_LENGTH = 200
MAX_SHADOW_TEXT_LENGTH = 20000

_DATE_META_MAP = {
    "article:published_time": "published",
    "og:published_time": "published",
    "og:article:published_time": "published",
    "article:modified_time": "updated",
    "og:updated_time": "updated",
    "og:article:modified_time": "updated",
}

_SHADOW_TEXT_JS = """
() => {
  function collectText(root, out) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        const p = node.parentElement;
        if (!p) return NodeFilter.FILTER_REJECT;
        const tag = p.tagName;
        if (tag === 'SCRIPT' || tag === 'STYLE' || tag === 'NOSCRIPT') return NodeFilter.FILTER_REJECT;
        const cs = getComputedStyle(p);
        if (cs && (cs.display === 'none' || cs.visibility === 'hidden')) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    let n;
    while ((n = walker.nextNode())) {
      const t = n.textContent.trim();
      if (t) out.push(t);
    }
    const all = root.querySelectorAll ? root.querySelectorAll('*') : [];
    for (const el of all) {
      if (el.shadowRoot) collectText(el.shadowRoot, out);
    }
  }
  const out = [];
  collectText(document.body, out);
  return out.join('\\n');
}
"""

DEFAULT_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,id;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
}


async def fetch_html(url: str, timeout: int = 25) -> str:
    """Fetch HTTP biasa (cepat)"""
    async with httpx.AsyncClient(
        follow_redirects=True, timeout=timeout, headers=DEFAULT_HEADERS
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


def _get_chrome_executable() -> str | None:
    # 1. Custom env var
    for env_var in ("CHROME_BIN", "BROWSER_EXECUTABLE_PATH"):
        val = os.getenv(env_var)
        if val and os.path.exists(val):
            return val

    # 2. Check system PATH
    for name in ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "chrome"):
        path = shutil.which(name)
        if path:
            return path

    # 3. Check Playwright's bundled chromium on Linux as fallback
    if sys.platform != "win32":
        candidates = glob.glob("/ms-playwright/chromium-*/chrome-linux/chrome")
        if candidates and os.path.exists(candidates[0]):
            return candidates[0]

    return None


def _run_nodriver_sync(url: str, wait_seconds: int) -> str:
    """
    Dijalankan di thread terpisah dengan event loop baru (asyncio.run).
    Di Linux server tanpa display fisik, pakai Xvfb (pyvirtualdisplay)
    supaya Chrome bisa jalan headless=False tanpa terdeteksi Turnstile.
    """
    display = None
    if sys.platform != "win32":
        try:
            from pyvirtualdisplay import Display
            display = Display(visible=0, size=(1920, 1080))
            display.start()
        except Exception as disp_err:
            print(f"[!] Warning: pyvirtualdisplay/Xvfb error: {disp_err}")
            display = None

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    async def _inner():
        browser = None
        try:
            chrome_path = _get_chrome_executable()
            start_kwargs = {
                "headless": False if (display is not None or sys.platform == "win32") else True,
                "sandbox": False,
                "browser_args": [
                    "--window-size=1920,1080",
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--disable-gpu",
                ],
            }
            if chrome_path:
                start_kwargs["browser_executable_path"] = chrome_path

            browser = await uc.start(**start_kwargs)
            page = await browser.get(url)

            max_wait = max(wait_seconds, 25)
            interval = 2
            elapsed = 0
            html = await page.get_content()
            while elapsed < max_wait:
                if "Performing security verification" not in html and \
                   "Just a moment" not in html and \
                   "cf_chl_opt" not in html:
                    break
                await asyncio.sleep(interval)
                elapsed += interval
                html = await page.get_content()

            return html
        finally:
            if browser is not None:
                try:
                    browser.stop()
                except Exception:
                    print(f"[!] nodriver stop() error:\n{traceback.format_exc()}")

    try:
        return asyncio.run(_inner())
    finally:
        if display is not None:
            try:
                display.stop()
            except Exception:
                pass


async def fetch_html_via_nodriver(url: str, timeout: int = 25, wait_seconds: int = 8) -> str:
    loop = asyncio.get_event_loop()
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            html = await loop.run_in_executor(
                pool, _run_nodriver_sync, url, wait_seconds
            )
        return html
    except Exception:
        print(f"[!] nodriver internal error:\n{traceback.format_exc()}")
        raise


def _extract_meta_dates(soup: BeautifulSoup):
    published = None
    updated = None

    for tag in soup.find_all("meta"):
        key = tag.get("property") or tag.get("name")
        content = tag.get("content")
        if key in _DATE_META_MAP and content:
            kind = _DATE_META_MAP[key]
            if kind == "published" and not published:
                published = content
            elif kind == "updated" and not updated:
                updated = content

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            data = json.loads(script.string or "{}")
        except (ValueError, TypeError):
            continue
        candidates = data if isinstance(data, list) else [data]
        for item in candidates:
            if not isinstance(item, dict):
                continue
            if not published and item.get("datePublished"):
                published = item["datePublished"]
            if not updated and item.get("dateModified"):
                updated = item["dateModified"]

    return published, updated


def _extract_with_readability(html: str) -> tuple[str | None, str]:
    try:
        doc = Document(html)
        title = (doc.short_title() or "").strip() or None
        content_html = doc.summary(html_partial=True)
        text = BeautifulSoup(content_html, "lxml").get_text(separator="\n")
        return title, clean_text(text)
    except Exception:
        return None, ""


def _avg_line_len(text: str) -> float:
    lines = [line for line in (text or "").split("\n") if line.strip()]
    return len(text or "") / max(1, len(lines))


def extract_article(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "lxml")

    result_json = trafilatura.extract(
        html,
        url=url,
        output_format="json",
        with_metadata=True,
        include_comments=False,
        favor_precision=True,
    )

    title = None
    content = ""
    site_name = None
    published = None
    method = None

    if result_json:
        data = json.loads(result_json)
        title = data.get("title")
        content = data.get("text") or ""
        site_name = data.get("sitename")
        published = data.get("date")
        method = "trafilatura"

    rb_title, rb_content = _extract_with_readability(html)
    traf_ok = len(content) >= MIN_CONTENT_LENGTH
    rb_ok = len(rb_content) >= MIN_CONTENT_LENGTH

    use_readability = False
    if rb_ok and traf_ok:
        use_readability = _avg_line_len(rb_content) > _avg_line_len(content)
    elif rb_ok and not traf_ok:
        use_readability = True
    elif not rb_ok and not traf_ok and len(rb_content) > len(content):
        use_readability = True

    if use_readability:
        content = rb_content
        method = "trafilatura+readability" if method else "readability"
        if not title:
            title = rb_title

    if not title:
        og_title = soup.find("meta", property="og:title")
        title = (og_title.get("content") if og_title else None) or (
            soup.title.string if soup.title else None
        )

    if not content:
        og_desc = soup.find("meta", property="og:description")
        content = og_desc.get("content") if og_desc else ""
        method = None

    meta_published, meta_updated = _extract_meta_dates(soup)
    published_at = normalize_date(published or meta_published)
    updated_at = normalize_date(meta_updated)

    return {
        "title": (title or "").strip() or None,
        "content": clean_text(content),
        "site_name": site_name,
        "published_at": published_at,
        "updated_at": updated_at,
        "extraction_method": method or "meta-fallback",
        "warning": None,
    }


async def _render_with_playwright(url: str, timeout_ms: int) -> tuple[str, str]:
    browser = await get_browser()
    context = await browser.new_context(
        user_agent=USER_AGENT,
        viewport={"width": 1280, "height": 1600},
        locale="id-ID",
    )
    page = await context.new_page()
    try:
        response = await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        if response is not None and response.status >= 400:
            raise RuntimeError(f"Server responded with status {response.status} for url '{url}' (rendered)")
        try:
            await page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        html = await page.content()
        try:
            shadow_text = await page.evaluate(_SHADOW_TEXT_JS)
        except Exception:
            shadow_text = ""
        return html, shadow_text
    finally:
        await context.close()


def _best_of(a: dict, b: dict) -> dict:
    return b if len(b.get("content") or "") > len(a.get("content") or "") else a


def _merge_prefer(primary: dict, fallback: dict) -> dict:
    return {
        "title": primary.get("title") or fallback.get("title"),
        "content": primary.get("content") or fallback.get("content"),
        "site_name": primary.get("site_name") or fallback.get("site_name"),
        "published_at": primary.get("published_at") or fallback.get("published_at"),
        "updated_at": primary.get("updated_at") or fallback.get("updated_at"),
        "extraction_method": primary.get("extraction_method"),
        "warning": primary.get("warning"),
    }


def _empty_result() -> dict:
    return {
        "title": None,
        "content": "",
        "site_name": None,
        "published_at": None,
        "updated_at": None,
        "extraction_method": None,
        "warning": None,
    }


_BLOCK_PAGE_MARKERS = [
    "you have been blocked",
    "attention required",
    "access denied",
    "checking your browser",
    "just a moment",
    "ddos protection by",
    "verify you are a human",
    "unusual traffic",
    "cloudflare ray id",
    "please enable javascript and cookies",
    "performing security verification",
    "uses a security service to protect against malicious bots",
]


def _is_block_page(result: dict) -> bool:
    haystack = f"{result.get('title') or ''} {(result.get('content') or '')[:500]}".lower()
    return any(marker in haystack for marker in _BLOCK_PAGE_MARKERS)


async def extract_generic(url: str, timeout: int = 25) -> dict:
    result = _empty_result()
    fetch_error = None

    try:
        html = await fetch_html(url, timeout=timeout)
        result = extract_article(html, url)
        if result["content"] and len(result["content"]) >= MIN_CONTENT_LENGTH:
            if not _is_block_page(result):
                return result
            fetch_error = "Blocked by the site's anti-bot protection"
            result = _empty_result()
    except Exception as exc:
        fetch_error = str(exc)

    try:
        rendered_html, shadow_text = await _render_with_playwright(url, timeout_ms=timeout * 1000)
        rendered_result = extract_article(rendered_html, url)
        if rendered_result["content"] and len(rendered_result["content"]) >= MIN_CONTENT_LENGTH:
            if not _is_block_page(rendered_result):
                rendered_result["extraction_method"] = "trafilatura-rendered"
                return _merge_prefer(rendered_result, result)
    except Exception as render_exc:
        fetch_error = f"{fetch_error} | Render failed: {render_exc}"

    try:
        print("[*] Terkena proteksi Cloudflare. Mengalihkan ke nodriver...")
        nodriver_html = await fetch_html_via_nodriver(url, timeout=timeout)
        print(f"[*] nodriver selesai. HTML length: {len(nodriver_html)} chars")
        print(f"[*] HTML snippet (first 500 chars):\n{nodriver_html[:500]}")

        nodriver_result = extract_article(nodriver_html, url)
        print(f"[*] Extracted content length: {len(nodriver_result.get('content') or '')} chars")
        print(f"[*] Title: {nodriver_result.get('title')}")

        if nodriver_result["content"] and len(nodriver_result["content"]) >= MIN_CONTENT_LENGTH:
            if not _is_block_page(nodriver_result):
                nodriver_result["extraction_method"] = "nodriver"
                print("[*] nodriver berhasil, content valid.")
                return _merge_prefer(nodriver_result, result)
            print("[!] nodriver dapat HTML tapi terdeteksi masih block page.")
        else:
            print(f"[!] nodriver content terlalu pendek: {len(nodriver_result.get('content') or '')} chars")
        fetch_error = f"{fetch_error} | nodriver returned insufficient/blocked content"
    except Exception as nd_exc:
        print(f"[!] nodriver full traceback:\n{traceback.format_exc()}")
        fetch_error = f"{fetch_error} | nodriver failed: {nd_exc}"

    raise RuntimeError(f"failed all metode. Error: {fetch_error}")  