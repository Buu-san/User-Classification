"""Pydantic request models for social_object partner endpoints."""

from __future__ import annotations

from pydantic import BaseModel


class SocialObjectRunRequest(BaseModel):
    partner_id: str
    file_id: str
    file_content: str  # Base64-encoded PDF
    source_filename: str | None = None
    retry: bool = False
    domain_name: str | None = None


class SocialObjectDeleteRequest(BaseModel):
    partner_id: str
    file_id: str
    domain_name: str | None = None