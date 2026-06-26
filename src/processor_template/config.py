"""Application configuration loaded from environment variables."""

import logging
import os

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

DATA_PATH: str = os.getenv("DATA_PATH") or "./data"
if not os.getenv("DATA_PATH"):
    logger.warning("DATA_PATH not set — using default: %s", DATA_PATH)

_cors_origins_raw = os.getenv("CORS_ALLOW_ORIGINS", "*").strip()
CORS_ALLOW_ORIGINS: list[str] = [origin.strip() for origin in _cors_origins_raw.split(",") if origin.strip()] or ["*"]
CORS_ALLOW_CREDENTIALS: bool = os.getenv("CORS_ALLOW_CREDENTIALS", "false").lower() == "true"

if CORS_ALLOW_CREDENTIALS and "*" in CORS_ALLOW_ORIGINS:
    logger.warning("CORS_ALLOW_CREDENTIALS=true with wildcard origin is unsafe. Forcing credentials off.")
    CORS_ALLOW_CREDENTIALS = False

MCP_HTTP_PATH: str = os.getenv("MCP_HTTP_PATH", "/mcp").strip() or "/mcp"
if not MCP_HTTP_PATH.startswith("/"):
    MCP_HTTP_PATH = f"/{MCP_HTTP_PATH}"

MAX_FILE_BYTES: int = int(os.getenv("MAX_FILE_BYTES", str(50 * 1024 * 1024)))
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()
HF_TOKEN: str | None = os.getenv("HF_TOKEN")