from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_protected_collection_route_requires_bearer_token() -> None:
    response = client.get("/api/v1/collections")
    assert response.status_code == 401


def test_protected_collection_route_rejects_invalid_bearer_token() -> None:
    response = client.get(
        "/api/v1/collections",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert response.status_code == 401
