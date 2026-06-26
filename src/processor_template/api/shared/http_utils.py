"""HTTP helpers shared by route modules."""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

from processor_template.config import MAX_FILE_BYTES

logger = logging.getLogger(__name__)

ClassifierHandler = Callable[[dict[str, Any]], dict[str, Any]]


def decode_base64_file_payload(file_content: str) -> bytes:
    content = file_content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="file_content is required")

    if "," in content:
        content = content.split(",", 1)[1]

    try:
        file_bytes = base64.b64decode(content, validate=True)
    except binascii.Error as error:
        raise HTTPException(status_code=400, detail=f"Invalid base64 file_content: {error}") from error

    if not file_bytes:
        raise HTTPException(status_code=400, detail="Decoded file_content is empty")

    if len(file_bytes) > MAX_FILE_BYTES:
        limit_mb = MAX_FILE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"File exceeds {limit_mb} MB limit")

    return file_bytes


async def execute_classifier_job(handler: ClassifierHandler, params: dict[str, Any]) -> dict[str, Any]:
    """Run sync classifier off the event loop (production-safe for CPU/IO bound jobs)."""
    try:
        result = await asyncio.to_thread(handler, params)
    except Exception as error:
        logger.exception("Classifier handler failed")
        raise HTTPException(status_code=500, detail="Internal processing error") from error

    if result.get("status") == "error":
        raise HTTPException(status_code=400, detail=result.get("detail", "Unknown error"))
    return result
