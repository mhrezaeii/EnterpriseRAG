import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


@pytest.mark.parametrize("action", ["download", "preview"])
def test_document_source_endpoints_require_authentication(action: str) -> None:
    response = client.get(f"/api/v1/documents/{uuid.uuid4()}/{action}")
    assert response.status_code == 401
