"""Tests for sample_catalog classifier."""

import base64

import pytest
from fastapi.testclient import TestClient

from processor_template.app import create_app
from processor_template.services.partners.sample_catalog.classifier import run

SAMPLE_CSV = """sku,name,quantity,unit_price
A001,Widget Alpha,2,10.5
B002,Widget Beta,1,20
"""


@pytest.fixture
def data_path(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_PATH", str(tmp_path))
    import processor_template.config as config

    monkeypatch.setattr(config, "DATA_PATH", str(tmp_path))
    return tmp_path


def test_run_writes_parquet_and_manifest(data_path):
    result = run(
        {
            "partner_id": "demo",
            "file_id": "catalog_001",
            "file_bytes": SAMPLE_CSV.encode("utf-8"),
            "source_filename": "catalog.csv",
        }
    )
    assert result["status"] == "success"
    assert result["row_count"] == 2

    parquet = (
        data_path
        / "partner=demo/project=default_project/catalog_ingestion/v1/files/catalog_001/lake/catalog_items.parquet"
    )
    assert parquet.exists()

    manifest = (
        data_path
        / "partner=demo/project=default_project/catalog_ingestion/v1/jobs/catalog_001.json"
    )
    assert manifest.exists()


def test_endpoint_run_and_delete(data_path):
    client = TestClient(create_app())
    payload = {
        "partner_id": "demo",
        "file_id": "catalog_endpoint",
        "file_content": base64.standard_b64encode(SAMPLE_CSV.encode("utf-8")).decode("ascii"),
        "source_filename": "catalog.csv",
    }

    response = client.post("/jobs/sample_catalog", json=payload)
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    delete_response = client.request(
        "DELETE",
        "/jobs/sample_catalog",
        json={"partner_id": "demo", "file_id": "catalog_endpoint"},
    )
    assert delete_response.status_code == 200
    assert delete_response.json()["status"] == "success"


# def test_auto_dispatcher_routes_csv(data_path):
#     client = TestClient(create_app())
#     response = client.post(
#         "/jobs/auto_dispatcher",
#         json={
#             "partner_code": "catalog",
#             "partner_id": "demo",
#             "file_id": "auto_001",
#             "file_content": base64.standard_b64encode(SAMPLE_CSV.encode("utf-8")).decode("ascii"),
#             "source_filename": "items.csv",
#         },
#     )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["dispatched_tool"] == "run_job_sample_catalog"
