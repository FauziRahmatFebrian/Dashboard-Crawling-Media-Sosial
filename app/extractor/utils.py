import datetime
from urllib.parse import urlparse

import dateparser


def get_domain(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return netloc


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    return "\n".join(lines)


def normalize_date(value) -> str | None:
    if not value:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.datetime.utcfromtimestamp(value).isoformat() + "Z"
        except (OverflowError, OSError, ValueError):
            return None
    parsed = dateparser.parse(str(value))
    if not parsed:
        return None
    return parsed.isoformat()
