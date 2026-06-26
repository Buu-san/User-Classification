"""Social object benchmark orchestration layer."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import re
from pathlib import Path
from typing import Any

from processor_template import config
from processor_template.services.partners.sample_catalog.engine.runner import (
    run_catalog_flow,
)

logger = logging.getLogger(__name__)

SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _input_dir() -> Path:
    return Path(config.DATA_PATH) / "input"


def _output_dir() -> Path:
    return Path(config.DATA_PATH) / "output"


def _jobs_dir() -> Path:
    return Path(config.DATA_PATH) / "jobs"


def _validate_ids(partner_id: str | None, file_id: str | None) -> dict[str, Any] | None:
    if not partner_id or not file_id:
        return {"status": "error", "detail": "partner_id and file_id are required"}

    if not SAFE_ID_RE.fullmatch(str(partner_id)):
        return {"status": "error", "detail": "partner_id is invalid"}

    if not SAFE_ID_RE.fullmatch(str(file_id)):
        return {"status": "error", "detail": "file_id is invalid"}

    return None


def _coerce_file_bytes(params: dict[str, Any]) -> bytes | None:
    file_bytes = params.get("file_bytes")
    if isinstance(file_bytes, (bytes, bytearray)) and file_bytes:
        return bytes(file_bytes)

    file_content = params.get("file_content")
    if isinstance(file_content, str) and file_content:
        try:
            return base64.b64decode(file_content, validate=True)
        except (binascii.Error, ValueError):
            return None

    return None


def delete_job_by_file(params: dict[str, Any]) -> dict[str, Any]:
    validation_error = _validate_ids(params.get("partner_id"), params.get("file_id"))
    if validation_error:
        return validation_error

    partner_id = str(params["partner_id"])
    file_id = str(params["file_id"])

    input_dir = _input_dir()
    output_dir = _output_dir()
    manifest_path = _jobs_dir() / f"{file_id}.json"

    deleted = False
    errors: list[str] = []

    try:
        if input_dir.exists():
            for artifact in input_dir.glob(f"{file_id}.*"):
                if artifact.exists():
                    artifact.unlink()
                    deleted = True

        if manifest_path.exists():
            manifest_path.unlink()
            deleted = True

    except OSError as error:
        errors.append(str(error))

    if errors:
        return {"status": "error", "detail": "; ".join(errors)}

    return {
        "status": "success",
        "partner_id": partner_id,
        "file_id": file_id,
        "removed": deleted,
        "detail": f"Deleted input file for {file_id}.",
    }


def run(params: dict[str, Any]) -> dict[str, Any]:
    validation_error = _validate_ids(params.get("partner_id"), params.get("file_id"))
    if validation_error:
        return validation_error

    file_bytes = _coerce_file_bytes(params)
    if not file_bytes:
        return {"status": "error", "detail": "file_bytes or file_content is required"}

    if len(file_bytes) > config.MAX_FILE_BYTES:
        limit_mb = config.MAX_FILE_BYTES // (1024 * 1024)
        return {"status": "error", "detail": f"File exceeds {limit_mb} MB limit"}

    partner_id = str(params["partner_id"])
    file_id = str(params["file_id"])
    retry = bool(params.get("retry", False))
    source_filename = params.get("source_filename") or f"{file_id}.pdf"

    source_ext = Path(source_filename).suffix.lower() or ".pdf"

    input_dir = _input_dir()
    output_dir = _output_dir()
    jobs_dir = _jobs_dir()

    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    jobs_dir.mkdir(parents=True, exist_ok=True)

    source_path = input_dir / f"{file_id}{source_ext}"
    existing_files = list(input_dir.glob(f"{file_id}.*"))

    if existing_files and not retry:
        return {
            "status": "error",
            "detail": f"file_id '{file_id}' already exists in data/input. Set retry=true to replace.",
        }

    try:
        if retry:
            for existing in existing_files:
                try:
                    existing.unlink()
                except OSError:
                    pass

        source_path.write_bytes(file_bytes)

        # run_catalog_flow: OCR file -> phân tích bằng 1 model LLM duy nhất
        # -> append/update kết quả vào 1 file cố định: data/output/output.xlsx
        # (tích lũy theo file_id).
        outcome = run_catalog_flow(source_path, output_dir, file_id)

        manifest = {
            "status": "success",
            "partner_id": partner_id,
            "file_id": file_id,
            "source_filename": source_filename,
            "output_path": outcome.get("output_path"),
            "row_count": outcome.get("row_count", 0),
            "columns": outcome.get("columns", []),
        }

        manifest_path = jobs_dir / f"{file_id}.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        return {
            "status": "success",
            "partner_id": partner_id,
            "file_id": file_id,
            "source_filename": source_filename,
            "output_path": outcome.get("output_path"),
            "manifest_path": str(manifest_path),
            "row_count": outcome.get("row_count", 0),
            "columns": outcome.get("columns", []),
        }

    except Exception as error:
        logger.exception("Social object benchmark failed")
        try:
            if source_path.exists():
                source_path.unlink()
        except OSError:
            pass
        return {"status": "error", "detail": f"social_object benchmark failed: {error}"}