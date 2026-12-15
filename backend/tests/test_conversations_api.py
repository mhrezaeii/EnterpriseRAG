import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.answers import AnswerRequest, AnswerResponse
from app.schemas.conversations import ConversationCreate

client = TestClient(app)


def test_conversation_endpoints_require_authentication() -> None:
    assert client.get("/api/v1/conversations").status_code == 401
    assert client.post("/api/v1/conversations", json={}).status_code == 401
    assert client.get(f"/api/v1/conversations/{uuid.uuid4()}").status_code == 401


def test_answer_endpoint_accepts_optional_conversation_id() -> None:
    conversation_id = uuid.uuid4()
    request = AnswerRequest(
        query="What is the retention policy?",
        collection_ids=[uuid.uuid4()],
        conversation_id=conversation_id,
    )
    assert request.conversation_id == conversation_id
    assert request.query == "What is the retention policy?"


def test_answer_request_defaults_to_new_conversation() -> None:
    request = AnswerRequest(query="Explain policy", collection_ids=[uuid.uuid4()])
    assert request.conversation_id is None


def test_conversation_create_rejects_empty_title() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ConversationCreate(title="")


def test_conversation_response_includes_conversation_id() -> None:
    response = AnswerResponse.model_validate(
        {
            "query": "q",
            "answer": "a",
            "abstained": False,
            "reason": None,
            "citations": [],
            "retrieval_diagnostics": {
                "total_ms": 1,
                "lexical_ms": 1,
                "embedding_ms": 0,
                "vector_ms": 0,
                "fusion_ms": 0,
                "lexical_candidates": 1,
                "vector_candidates": 0,
                "returned": 1,
                "filters_applied": False,
                "collection_scope_size": 1,
            },
            "conversation_id": str(uuid.uuid4()),
        }
    )
    assert response.conversation_id is not None
