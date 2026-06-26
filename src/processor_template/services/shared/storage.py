"""Shared helpers for partner storage layout and path safety."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path


def normalize_project_name(name: str | None) -> str:
    if not name or not str(name).strip():
        return "default_project"
    normalized = unicodedata.normalize("NFKD", str(name).strip())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = normalized.replace("đ", "d").replace("Đ", "d")
    normalized = normalized.lower()
    normalized = re.sub(r"[^a-z0-9\s_-]", "", normalized)
    normalized = re.sub(r"[\s_-]+", "_", normalized).strip("_")
    return normalized or "default_project"


def is_safe_segment(value: str, *, max_length: int = 128) -> bool:
    if not value or len(value) > max_length:
        return False
    if value in {".", ".."}:
        return False
    forbidden = ("/", "\\", "..", "\x00")
    return not any(token in value for token in forbidden)


def is_safe_file_id(file_id: str) -> bool:
    return is_safe_segment(file_id)


def is_safe_partner_id(partner_id: str) -> bool:
    return is_safe_segment(partner_id)


def safe_basename(filename: str, *, default: str = "upload.bin") -> str:
    candidate = Path(filename).name.strip()
    if not candidate or candidate in {".", ".."}:
        return default
    if not is_safe_segment(candidate, max_length=255):
        return default
    return candidate


def partner_root(data_path: str, partner_id: str, ingestion_name: str, domain_name: str | None = None) -> Path:
    project_slug = normalize_project_name(domain_name)
    return Path(data_path).resolve() / f"partner={partner_id}" / f"project={project_slug}" / ingestion_name / "v1"


def job_manifest_path(
    data_path: str,
    partner_id: str,
    file_id: str,
    ingestion_name: str,
    domain_name: str | None = None,
) -> Path:
    return partner_root(data_path, partner_id, ingestion_name, domain_name) / "jobs" / f"{file_id}.json"


def file_storage_path(
    data_path: str,
    partner_id: str,
    file_id: str,
    ingestion_name: str,
    domain_name: str | None = None,
) -> Path:
    return partner_root(data_path, partner_id, ingestion_name, domain_name) / "files" / file_id


def ensure_data_path_ready(data_path: str) -> tuple[bool, str]:
    root = Path(data_path).resolve()
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError as error:
        return False, str(error)
    return True, str(root)
