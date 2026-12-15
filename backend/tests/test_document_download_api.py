import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_document_download_requires_authentication() -> None:
    response = client.get(f"/api/v1/documents/{uuid.uuid4()}/download")
    assert response.status_code == 401
