from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_audit_events_endpoint_requires_authentication() -> None:
    response = client.get("/api/v1/audit-events")
    assert response.status_code == 401


def test_audit_events_requires_authentication_before_query_validation() -> None:
    response = client.get("/api/v1/audit-events?limit=0")
    assert response.status_code == 401
