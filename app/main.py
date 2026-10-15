from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import models  # noqa: F401  ensures models are registered on Base
from app.browser_manager import close_browser
from app.config import settings
from app.db import Base, engine
from app.db_migrate import migrate_existing_columns
from app.routers import admin_data, admin_panel, keys, scrape, search,scrape_social

BASE_DIR = Path(__file__).resolve().parent

DOCS_ALLOWED_OPERATIONS = {
    ("/scrape", "POST"),
    ("/search-google", "POST"),
    ("/scrape-social-media", "POST"),
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    import os
    try:
        os.makedirs("/tmp", exist_ok=True)
        try:
            os.chmod("/tmp", 0o1777)
        except Exception:
            pass
    except Exception:
        pass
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


def get_custom_openapi():
    schema = get_openapi(
        title=f"{app.title} API",
        version=app.version,
        description="Cara pakai endpoint /scrape, /search-google, dan revoke API key.",
        routes=_docs_routes(),
    )
    # Sembunyikan param provider dan context dari dokumentasi API /search-google (hanya internal)
    components = schema.get("components", {})
    schemas = components.get("schemas", {})
    if "SearchGoogleRequest" in schemas:
        props = schemas["SearchGoogleRequest"].get("properties", {})
        props.pop("provider", None)
        props.pop("context", None)
        req = schemas["SearchGoogleRequest"].get("required", [])
        if isinstance(req, list):
            if "provider" in req:
                req.remove("provider")
            if "context" in req:
                req.remove("context")
    return schema


@app.get("/admin/openapi.json", include_in_schema=False)
async def admin_openapi():
    return JSONResponse(get_custom_openapi())


@app.get("/admin/docs", include_in_schema=False)
async def admin_docs():
    return get_swagger_ui_html(openapi_url="/admin/openapi.json", title=f"{app.title} — API Docs")


@app.get("/admin/redoc", include_in_schema=False)
async def admin_redoc():
    return get_redoc_html(openapi_url="/admin/openapi.json", title=f"{app.title} — API Docs")
