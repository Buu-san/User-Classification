"""Partner routes for social_object benchmark module."""

from __future__ import annotations

import logging

from fastapi import APIRouter

from processor_template.api.shared.http_utils import decode_base64_file_payload, execute_classifier_job
from processor_template.models.social_object import SocialObjectDeleteRequest, SocialObjectRunRequest
from processor_template.services.partners.sample_catalog.classifier import (
    delete_job_by_file as social_object_delete_job_by_file,
)
from processor_template.services.partners.sample_catalog.classifier import run as social_object_run
from processor_template.tools.registry import ToolType, registry

logger = logging.getLogger(__name__)

PARTNER_CODE = "catalog"

router = APIRouter(tags=["social_object"])

registry.register(
    name="run_job_sample_catalog",
    description=(
        "Benchmark module — đọc PDF bài viết mạng xã hội từ data/pdfs, "
        "chạy nhiều model, xuất Excel kết quả và CSV benchmark."
    ),
    partner_code=PARTNER_CODE,
    tool_type=ToolType.FILE_PROCESSING,
    supported_extensions=[".pdf"],
    on_delete_action="delete_job_sample_catalog_by_file",
)

registry.register(
    name="delete_job_sample_catalog_by_file",
    description="Xóa trạng thái benchmark social_object theo file_id.",
    partner_code=PARTNER_CODE,
    tool_type=ToolType.FILE_DELETE,
)


@router.post("/jobs/sample_catalog", operation_id="run_job_sample_catalog")
async def run_job_sample_catalog(request: SocialObjectRunRequest) -> dict:
    file_bytes = decode_base64_file_payload(request.file_content)
    return await execute_classifier_job(
        social_object_run,
        {
            "partner_id": request.partner_id,
            "file_id": request.file_id,
            "retry": request.retry,
            "file_bytes": file_bytes,
            "source_filename": request.source_filename,
            "domain_name": request.domain_name,
        },
    )


@router.delete("/jobs/sample_catalog", operation_id="delete_job_sample_catalog_by_file")
async def delete_job_sample_catalog_by_file(request: SocialObjectDeleteRequest) -> dict:
    return await execute_classifier_job(
        social_object_delete_job_by_file,
        {
            "partner_id": request.partner_id,
            "file_id": request.file_id,
            "domain_name": request.domain_name,
        },
    )