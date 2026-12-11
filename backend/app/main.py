from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.api.v1 import api_router
from app.core.config import get_settings, validate_production_settings
from app.core.database import get_engine

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _configure_logging() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


class SecurityAndCacheHeaderMiddleware(BaseHTTPMiddleware):
    """Apply hardened HTTP security headers, Cloudflare-safe Cache-Control split, and X-Robots-Tag."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        path = request.url.path
        settings = get_settings()

        # Prevent search engine indexing across the entire private domain
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=(), payment=(), usb=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "font-src 'self' data:; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'"
        )
        if settings.https_enabled:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        if path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path.startswith("/api/") or path in ("/", "/index.html") or not Path(path).suffix:
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
            response.headers["Pragma"] = "no-cache"

        return response


def create_app() -> FastAPI:
    _configure_logging()
    settings = get_settings()
    validate_production_settings(settings)

    app = FastAPI(
        title="房租管理系统 API",
        version="1.0.0",
        docs_url=None if settings.https_enabled else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.https_enabled else "/api/openapi.json",
    )

    app.add_middleware(SecurityAndCacheHeaderMiddleware)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict):
            payload = {"code": detail.get("code", "HTTP_ERROR"), "detail": detail.get("detail", str(detail)), **detail}
        else:
            payload = {"code": "HTTP_ERROR", "detail": str(detail)}
        return JSONResponse(status_code=exc.status_code, content=payload, headers=exc.headers)

    @app.get("/api/v1/health", tags=["system"])
    def health_check() -> dict:
        cfg = get_settings()
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            journal_mode = conn.execute(text("PRAGMA journal_mode;")).scalar()
            foreign_keys = conn.execute(text("PRAGMA foreign_keys;")).scalar()
        if cfg.https_enabled:
            return {"status": "ok"}
        return {
            "status": "ok",
            "database": "ok",
            "journal_mode": str(journal_mode).lower() if journal_mode else "",
            "foreign_keys": int(foreign_keys or 0),
        }

    app.include_router(api_router, prefix="/api/v1")

    # Mount pre-built frontend static assets if present
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if STATIC_DIR.exists():
            candidate = (STATIC_DIR / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and STATIC_DIR.resolve() in candidate.parents
            ):
                return FileResponse(candidate)
            index_file = STATIC_DIR / "index.html"
            if index_file.is_file():
                return FileResponse(index_file)
        return JSONResponse(
            status_code=200,
            content={"message": "Rent Management Backend is running. Frontend static build not found yet."},
        )

    return app


app = create_app()
