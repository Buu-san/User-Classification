"""Universal auto-dispatcher route."""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel

from processor_template.api.shared.http_utils import decode_base64_file_payload, execute_classifier_job
from processor_template.services.shared.auto_dispatcher.classifier import run as dispatcher_run

logger = logging.getLogger(__name__)

router = APIRouter(tags=["auto_dispatcher"])


class AutoDispatcherRequest(BaseModel):
    partner_id: Optional[str] = None
    partner_code: Optional[str] = None
    file_id: str
    file_content: str
    source_filename: Optional[str] = None
    retry: bool = False
    domain_name: Optional[str] = None


@router.post("/jobs/auto_dispatcher", operation_id="run_job_auto_dispatcher")
async def run_job_auto_dispatcher(request: AutoDispatcherRequest) -> dict:
    file_bytes = decode_base64_file_payload(request.file_content)
    return await execute_classifier_job(
        dispatcher_run,
        {
            "partner_id": request.partner_id,
            "partner_code": request.partner_code,
            "file_id": request.file_id,
            "file_bytes": file_bytes,
            "source_filename": request.source_filename,
            "retry": request.retry,
            "domain_name": request.domain_name,
        },
    )
