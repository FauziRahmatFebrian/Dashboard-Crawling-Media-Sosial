from app.extractor.generic import extract_generic
from app.extractor.social import detect_platform, extract_social


async def extract(url: str, timeout: int = 25) -> dict:
    platform = detect_platform(url)
    try:
        if platform:
            data = await extract_social(url, timeout_ms=timeout * 1000)
        else:
            data = await extract_generic(url, timeout=timeout)
        data["url"] = url
        data["success"] = True
        data["error"] = None
        return data
    except Exception as exc:
        return {
            "url": url,
            "title": None,
            "content": None,
            "site_name": None,
            "published_at": None,
            "updated_at": None,
            "extraction_method": None,
            "warning": None,
            "success": False,
            "error": str(exc),
        }
