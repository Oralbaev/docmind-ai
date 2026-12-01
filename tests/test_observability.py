from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families
from structlog.testing import capture_logs

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client():
    def unauthenticated():
        raise HTTPException(status_code=401)

    app.dependency_overrides[get_current_user] = unauthenticated
    app.dependency_overrides[get_db] = lambda: None
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.pop(get_current_user)
        app.dependency_overrides.pop(get_db)


def test_http_metrics_and_logs_use_route_templates(client):
    document_id = uuid4()
    private_value = "example-secret-value"
    with capture_logs() as logs:
        assert client.get("/health").status_code == 200
        assert client.get(f"/documents/{document_id}?secret={private_value}").status_code == 401
        assert client.get(f"/unknown/{private_value}").status_code == 404
        assert client.get("/ready").status_code == 500
        assert client.post(
            "/auth/login", headers={"Content-Length": str(12 * 1024 * 1024)}
        ).status_code == 413
        response = client.get("/metrics")

    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert all(value not in response.text + repr(logs) for value in (private_value, str(document_id)))
    samples = [
        sample
        for family in text_string_to_metric_families(response.text)
        for sample in family.samples
    ]
    counters = {
        (sample.labels["method"], sample.labels["route"], sample.labels["status"])
        for sample in samples
        if sample.name == "docmind_http_requests_total"
    }
    assert {
        ("GET", "/health", "200"),
        ("GET", "/documents/{document_id}", "401"),
        ("GET", "unmatched", "404"),
        ("GET", "/ready", "500"),
        ("POST", "unmatched", "413"),
    }.issubset(counters)
    assert any(sample.name == "docmind_http_request_duration_seconds_bucket" for sample in samples)
    assert len(logs) == 5
    assert any(log["log_level"] == "error" and log["route"] == "/ready" for log in logs)
