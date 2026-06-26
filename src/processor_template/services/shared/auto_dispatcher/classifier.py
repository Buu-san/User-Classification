from __future__ import annotations

import base64
import binascii
import logging
import os
from typing import Any, Callable

from processor_template.services.partners.sample_catalog.classifier import (
    run as run_sample_catalog,
)
from processor_template.tools.dispatcher_map import get_handler
from processor_template.tools.registry import ToolType, registry

logger = logging.getLogger(__name__)

_PARTNER_ALIASES = {
    "catalog": "sample_catalog",
}


def _normalize_partner_code(partner_code: str | None) -> str | None:
    if not partner_code:
        return None
    normalized = str(partner_code).strip().lower()
    return _PARTNER_ALIASES.get(normalized, normalized)


def _coerce_file_bytes(params: dict[str, Any]) -> bytes | None:
    file_bytes = params.get("file_bytes")
    if isinstance(file_bytes, bytes) and file_bytes:
        return file_bytes

    if isinstance(file_bytes, bytearray) and file_bytes:
        return bytes(file_bytes)

    file_content = params.get("file_content")
    if isinstance(file_content, str) and file_content:
        try:
            return base64.b64decode(file_content, validate=True)
        except (binascii.Error, ValueError):
            return None

    return None


def _pick_handler(
    filename: str,
    partner_code: str | None,
) -> tuple[str | None, Callable[[dict[str, Any]], dict[str, Any]] | None]:
    extension = os.path.splitext(filename)[1].lower()
    normalized_partner_code = _normalize_partner_code(partner_code)

    if normalized_partner_code == "sample_catalog" and extension == ".csv":
        return "run_job_sample_catalog", run_sample_catalog

    candidates = (
        registry.get_tools_for_partner(normalized_partner_code)
        if normalized_partner_code
        else registry.all_tools()
    )

    for tool in candidates:
        if (
            tool.tool_type == ToolType.FILE_PROCESSING
            and extension in tool.supported_extensions
        ):
            return tool.name, get_handler(tool.name)

    for tool in registry.all_tools():
        if (
            tool.tool_type == ToolType.FILE_PROCESSING
            and extension in tool.supported_extensions
        ):
            return tool.name, get_handler(tool.name)

    return None, None


def run(params: dict[str, Any]) -> dict[str, Any]:
    partner_id = params.get("partner_id")
    partner_code = params.get("partner_code")
    normalized_partner_code = _normalize_partner_code(partner_code)
    file_id = params.get("file_id")
    source_filename = params.get("source_filename") or f"{file_id}.bin"
    file_bytes = _coerce_file_bytes(params)

    if not partner_id:
        return {"status": "error", "detail": "partner_id is required"}

    if not file_id:
        return {"status": "error", "detail": "file_id is required"}

    if not file_bytes:
        return {"status": "error", "detail": "file_bytes or file_content is required"}

    tool_name, handler = _pick_handler(source_filename, partner_code)
    if not tool_name or handler is None:
        return {
            "status": "error",
            "detail": f"No registered tool supports extension for file: {source_filename}",
        }

    logger.info("Auto-dispatching %s -> %s", source_filename, tool_name)

    try:
        result = handler(
            {
                "partner_id": partner_id,
                "partner_code": normalized_partner_code,
                "file_id": file_id,
                "file_bytes": file_bytes,
                "source_filename": source_filename,
                "retry": params.get("retry", False),
                "domain_name": params.get("domain_name"),
                "project_name": params.get("project_name") or "default_project",
            }
        )
    except Exception as exc:
        logger.exception("Auto-dispatch failed for %s", source_filename)
        return {"status": "error", "detail": str(exc), "dispatched_tool": tool_name}

    if isinstance(result, dict):
        result["dispatched_tool"] = tool_name
        return result

    return {
        "status": "error",
        "detail": f"Handler {tool_name} returned invalid response type",
        "dispatched_tool": tool_name,
    }