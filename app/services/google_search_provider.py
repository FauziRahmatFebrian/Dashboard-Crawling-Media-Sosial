import json

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import google_tokens as tokens_service
from app.services.country_params import get_country_params
from app.services.language_params import get_language_params

SEARCH_API_URL = "https://www.googleapis.com/customsearch/v1"


def _lr_code(language_code: str) -> str:
    if "-" in language_code:
        base, region = language_code.split("-", 1)
        return f"lang_{base}-{region.upper()}"
    return f"lang_{language_code}"


async def ping_credentials(api_key: str, cx: str) -> tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                SEARCH_API_URL,
                params={"key": api_key, "cx": cx, "q": "test", "num": 1},
            )
    except httpx.HTTPError as exc:
        return False, f"Connection error: {exc}"

    if resp.status_code == 200:
        return True, resp.text[:4000]
    return False, f"HTTP {resp.status_code}: {resp.text[:500]}"


async def run_search(db: AsyncSession, *, query: str, num: int, country: str, language: str, page: int) -> dict:
    _, params = get_country_params(country)
    lang_code, lang_name = get_language_params(language)
    tokens = await tokens_service.get_usable_tokens(db)

    if not tokens:
        return {"success": False, "error": "No search provider token available", "results": [], "token_id": None}

    clamped_num = max(1, min(num or 10, 10))
    start = max(1, (max(1, page or 1) - 1) * clamped_num + 1)

    query_params = {
        "q": query,
        "num": clamped_num,
        "start": start,
        "gl": params["gl"],
        "lr": _lr_code(lang_code),
    }

    last_error = "No search provider token available"

    async with httpx.AsyncClient(timeout=20) as client:
        for token in tokens:
            try:
                resp = await client.get(
                    SEARCH_API_URL,
                    params={**query_params, "key": token.api_key, "cx": token.cx},
                )
            except httpx.HTTPError as exc:
                last_error = f"Provider connection error: {exc}"
                await tokens_service.mark_token_result(db, token, status="error", response_snippet=last_error)
                continue

            if resp.status_code == 200:
                data = resp.json()
                await tokens_service.mark_token_result(db, token, status="active", response_snippet=json.dumps(data))
                items = data.get("items") or []
                results = [
                    {
                        "title": item.get("title") or "",
                        "link": item.get("link") or "",
                        "description": item.get("snippet") or "",
                    }
                    for item in items
                ]
                return {
                    "success": True,
                    "results": results,
                    "token_id": token.id,
                    "location_requested": params["name"],
                    "location_used": params["name"],
                    "google_domain": params["domain_engine"],
                    "hl": lang_code,
                    "gl": params["gl"],
                }

            body_text = resp.text[:2000]
            if resp.status_code in (401, 403):
                last_error = f"Provider credentials rejected (HTTP {resp.status_code})"
                await tokens_service.mark_token_result(db, token, status="expired", response_snippet=body_text)
                continue
            if resp.status_code == 429:
                last_error = "Provider rate limit reached"
                await tokens_service.mark_token_result(db, token, status="error", response_snippet=body_text)
                continue

            last_error = f"Provider error (HTTP {resp.status_code})"
            await tokens_service.mark_token_result(db, token, status="error", response_snippet=body_text)

    return {"success": False, "error": last_error, "results": [], "token_id": None}
