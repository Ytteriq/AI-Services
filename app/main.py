"""
app/main.py – FastAPI application factory.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.security.csrf import CSRFMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.APP_NAME,
        description="Multi-tenant AI chatbot data-ingestion backend.",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CSRF validation runs inside CORS so 403 error responses still receive CORS headers.
    app.add_middleware(CSRFMiddleware)

    # CORS (credentials enabled; wildcard '*' is forbidden by config validation)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-CSRF-Token", "X-Requested-With"],
        expose_headers=[settings.CSRF_HEADER_NAME],
    )

    # Import and register routers
    from app.routes.health import router as health_router
    from app.routes.auth import router as auth_router
    from app.routes.knowledge_bases import router as kb_router
    from app.routes.websites import router as websites_router
    from app.routes.documents import router as documents_router
    from app.routes.sources import router as sources_router
    from app.routes.ingestion_jobs import router as jobs_router
    from app.routes.chat import router as chat_router
    from app.routes.widget import router as widget_router
    from app.routes.conversations import router as conversations_router
    from app.routes.usage import router as usage_router

    prefix = "/api/v1"
    app.include_router(health_router, prefix=prefix)
    app.include_router(auth_router, prefix=prefix)
    app.include_router(kb_router, prefix=prefix)
    app.include_router(websites_router, prefix=prefix)
    app.include_router(documents_router, prefix=prefix)
    app.include_router(sources_router, prefix=prefix)
    app.include_router(jobs_router, prefix=prefix)
    app.include_router(chat_router, prefix=prefix)
    app.include_router(widget_router, prefix=prefix)
    app.include_router(conversations_router, prefix=prefix)
    app.include_router(usage_router, prefix=prefix)

    from fastapi.responses import FileResponse
    from pathlib import Path

    @app.get("/widget.js", include_in_schema=False)
    def serve_widget_js():
        root_dir = Path(__file__).parent.parent
        candidates = [
            root_dir / "public" / "widget.js",
            root_dir / "frontend" / "public" / "widget.js",
        ]
        for c in candidates:
            if c.exists():
                return FileResponse(c, media_type="application/javascript")
        return FileResponse(candidates[0], media_type="application/javascript")

    logger.info("Application '%s' started (env=%s)", settings.APP_NAME, settings.APP_ENV)
    return app


app = create_app()
