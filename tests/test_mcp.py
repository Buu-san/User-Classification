"""Smoke tests for FastMCP integration."""

from fastapi.testclient import TestClient

from processor_template.app import create_app
from processor_template.config import MCP_HTTP_PATH


def test_mcp_route_is_mounted():
    client = TestClient(create_app())
    response = client.get(MCP_HTTP_PATH)
    # FastMCP stateless HTTP may return 405/406 on bare GET — route must exist (not 404).
    assert response.status_code != 404


def test_openapi_lists_operation_ids_for_mcp_tools():
    client = TestClient(create_app())
    schema = client.get("/openapi.json").json()
    operation_ids = {
        operation.get("operationId")
        for path_item in schema.get("paths", {}).values()
        for operation in path_item.values()
        if isinstance(operation, dict)
    }
    assert "run_job_sample_catalog" in operation_ids
    assert "get_partner_tools" in operation_ids
    assert "health_check" in operation_ids
