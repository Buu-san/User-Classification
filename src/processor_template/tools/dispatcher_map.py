"""Central mapping of tool operation_id → Python handler."""

from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)

Handler = Callable[[dict[str, Any]], dict[str, Any]]

EXECUTION_MAP: dict[str, Handler] = {}


def register_handler(tool_name: str, handler: Handler) -> None:
    EXECUTION_MAP[tool_name] = handler
    logger.debug("Registered handler for tool: %s", tool_name)


def get_handler(tool_name: str) -> Handler | None:
    return EXECUTION_MAP.get(tool_name)


# --- SAMPLE CATALOG (module mẫu) ---
from processor_template.services.partners.sample_catalog.classifier import (  # noqa: E402
    delete_job_by_file as sample_catalog_delete,
)
from processor_template.services.partners.sample_catalog.classifier import run as sample_catalog_run  # noqa: E402

register_handler("run_job_sample_catalog", sample_catalog_run)
register_handler("delete_job_sample_catalog_by_file", sample_catalog_delete)
