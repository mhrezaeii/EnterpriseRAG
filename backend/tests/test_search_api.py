import uuid

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.schemas.search import SearchRequest

client = TestClient(app)


def test_search_endpoint_requires_authentication() -> None:
    response = client.post(
        "/api/v1/search",
        json={"query": "policy retention", "collection_ids": [str(uuid.uuid4())]},
    )
    assert response.status_code == 401


def test_search_request_rejects_empty_collection_scope() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(query="policy retention", collection_ids=[])


@pytest.mark.parametrize("limit", [0, 51])
def test_search_request_rejects_out_of_range_limit(limit: int) -> None:
    with pytest.raises(ValidationError):
        SearchRequest(query="policy retention", collection_ids=[uuid.uuid4()], limit=limit)


def test_search_filters_validate_page_range_and_filter_limits() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(
            query="security policy",
            collection_ids=[uuid.uuid4()],
            filters={"page_from": 4, "page_to": 2},
        )
    with pytest.raises(ValidationError):
        SearchRequest(
            query="security policy",
            collection_ids=[uuid.uuid4()],
            filters={"source_filenames": [""]},
        )


def test_answer_endpoint_requires_authentication() -> None:
    response = client.post(
        "/api/v1/answers",
        json={"query": "policy", "collection_ids": [str(uuid.uuid4())]},
    )
    assert response.status_code == 401
