"""Contract tests — payload limits, path safety, readiness."""

import base64

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from processor_template.api.shared.http_utils import decode_base64_file_payload
from processor_template.app import create_app
from processor_template.config import MAX_FILE_BYTES
from processor_template.services.partners.sample_catalog.classifier import run


def test_rejects_oversized_payload():
    oversized = b"x" * (MAX_FILE_BYTES + 1)
    encoded = base64.standard_b64encode(oversized).decode("ascii")
    with pytest.raises(HTTPException) as exc_info:
        decode_base64_file_payload(encoded)
    assert exc_info.value.status_code == 413


def test_rejects_unsafe_partner_id(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_PATH", str(tmp_path))
    import processor_template.config as config

    monkeypatch.setattr(config, "DATA_PATH", str(tmp_path))

    result = run(
        {
            "partner_id": "../evil",
            "file_id": "f1",
            "file_bytes": b"sku,name,quantity,unit_price\nA,B,1,1\n",
        }
    )
    assert result["status"] == "error"
    assert "partner_id" in result["detail"]


def test_ready_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_PATH", str(tmp_path))
    import processor_template.config as config

    monkeypatch.setattr(config, "DATA_PATH", str(tmp_path))

    client = TestClient(create_app())
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"
