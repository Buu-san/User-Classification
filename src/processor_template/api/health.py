"""Health and readiness endpoints."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from processor_template.version import __version__
from processor_template.config import DATA_PATH
from processor_template.services.shared.storage import ensure_data_path_ready

router = APIRouter(tags=["health"])


@router.get("/health", operation_id="health_check")
async def health_check() -> dict[str, str]:
    """Liveness — process is up."""
    return {"status": "healthy", "version": __version__}


@router.get("/ready", operation_id="readiness_check", response_model=None)
async def readiness_check() -> JSONResponse:
    """Readiness — DATA_PATH writable (dùng cho K8s/Docker healthcheck)."""
    ok, detail = ensure_data_path_ready(DATA_PATH)
    body = {"status": "ready" if ok else "not_ready", "version": __version__, "data_path": detail}
    if not ok:
        return JSONResponse(status_code=503, content={**body, "detail": detail})
    return JSONResponse(status_code=200, content=body)
