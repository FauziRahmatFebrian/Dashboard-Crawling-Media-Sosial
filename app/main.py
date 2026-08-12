from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.sessions import SessionMiddleware

from app import models  # noqa: F401  ensures models are registered on Base
from app.browser_manager import close_browser
from app.config import settings
from app.db import Base, engine, get_db
from app.db_migrate import migrate_existing_columns
from app.routers import admin_data, admin_panel, keys, scrape, search,scrape_social
from app.session_auth import get_session_user, require_session_user

BASE_DIR = Path(__file__).resolve().parent

DOCS_ALLOWED_OPERATIONS = {
    ("/scrape", "POST"),
    ("/search-google", "POST"),
    ("/scrape-social-media", "POST"),
    ("/api/admin/keys/{key_id}/revoke", "POST"),
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await migrate_existing_columns()
    yield
    await close_browser()
    await engine.dispose()


app = FastAPI(
    title="Crawl Odeva",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    session_cookie="ecabvc_session",
    same_site="lax",
    https_only=False,
    max_age=60 * 60 * 12,
)

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(scrape.router)
app.include_router(search.router)
app.include_router(keys.router)
app.include_router(admin_panel.router)
app.include_router(admin_data.router)
app.include_router(scrape_social.router)

@app.get("/")
async def root():
    return RedirectResponse("/admin/login", status_code=303)


@app.get("/health")
async def health():
    return {"status": "ok"}


def _iter_api_routes():
    for route in app.routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from (r for r in route.original_router.routes if isinstance(r, APIRoute))


def _docs_routes():
    return [
        route
        for route in _iter_api_routes()
        if any((route.path, method) in DOCS_ALLOWED_OPERATIONS for method in route.methods)
    ]


@app.get("/admin/openapi.json", include_in_schema=False)
async def admin_openapi(_user=Depends(require_session_user)):
    return JSONResponse(
        get_openapi(
            title=f"{app.title} API",
            version=app.version,
            description="Cara pakai endpoint /scrape, /search-google, dan revoke API key.",
            routes=_docs_routes(),
        )
    )


@app.get("/admin/docs", include_in_schema=False)
async def admin_docs(request: Request, db: AsyncSession = Depends(get_db)):
    if not await get_session_user(request, db):
        return RedirectResponse("/admin/login", status_code=303)
    return get_swagger_ui_html(openapi_url="/admin/openapi.json", title=f"{app.title} — API Docs")


@app.get("/admin/redoc", include_in_schema=False)
async def admin_redoc(request: Request, db: AsyncSession = Depends(get_db)):
    if not await get_session_user(request, db):
        return RedirectResponse("/admin/login", status_code=303)
    return get_redoc_html(openapi_url="/admin/openapi.json", title=f"{app.title} — API Docs")
