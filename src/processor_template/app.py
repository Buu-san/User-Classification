"""Application factory — FastAPI + FastMCP (pattern từ processor-v2)."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastmcp import FastMCP

from processor_template.api.health import router as health_router
from processor_template.api.partners.sample_catalog.routes import router as sample_catalog_router
from processor_template.api.shared.auto_dispatcher.routes import router as auto_dispatcher_router
from processor_template.config import (
    CORS_ALLOW_CREDENTIALS,
    CORS_ALLOW_ORIGINS,
    DATA_PATH,
    LOG_LEVEL,
    MCP_HTTP_PATH,
)
from processor_template.services.shared.storage import ensure_data_path_ready
from processor_template.tools.registry import router as tools_router

# Import dispatcher_map so handlers are registered at startup.
import processor_template.tools.dispatcher_map  # noqa: F401

from processor_template.version import __version__

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def _app_lifespan(application: FastAPI):
    ok, detail = ensure_data_path_ready(DATA_PATH)
    if not ok:
        logger.warning("DATA_PATH not writable: %s", detail)
    else:
        logger.info("DATA_PATH ready at %s", detail)
    yield


def _build_api_router() -> FastAPI:
    """Inner FastAPI app — toàn bộ REST routes trước khi bọc MCP."""
    api = FastAPI(
        title="Processor Service Template API",
        description="REST endpoints cho processor modules",
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    api.include_router(health_router)
    api.include_router(tools_router)
    api.include_router(sample_catalog_router)
    api.include_router(auto_dispatcher_router)

    return api


def create_app() -> FastAPI:
    """Tạo app ngoài: gộp REST routes + MCP HTTP transport."""
    api = _build_api_router()

    mcp = FastMCP.from_fastapi(app=api, name="Processor Template MCP")
    mcp_app = mcp.http_app(path=MCP_HTTP_PATH, stateless_http=True)

    @asynccontextmanager
    async def combined_lifespan(application: FastAPI):
        async with mcp_app.lifespan(application):
            async with _app_lifespan(application):
                yield

    application = FastAPI(
        title="Processor Service Template",
        description="Template processor service với REST API và MCP (FastMCP)",
        version=__version__,
        routes=[*mcp_app.routes, *api.routes],
        lifespan=combined_lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    application.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ALLOW_ORIGINS,
        allow_credentials=CORS_ALLOW_CREDENTIALS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    return application


app = create_app()
