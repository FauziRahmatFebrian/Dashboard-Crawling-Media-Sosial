import uuid
from pathlib import Path

from fastapi import UploadFile

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".svg", ".ico", ".webp"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "static" / "uploads"


async def save_branding_upload(file: UploadFile, prefix: str) -> str:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file format: {ext or '(no extension)'}")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("Maximum file size is 2MB")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{prefix}-{uuid.uuid4().hex}{ext}"
    target = UPLOAD_DIR / filename
    target.write_bytes(content)

    return f"/static/uploads/{filename}"
