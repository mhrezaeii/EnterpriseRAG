from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app

client = TestClient(app)


def test_liveness_returns_alive() -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness_returns_ready_when_database_is_available(monkeypatch) -> None:
    async def ready() -> bool:
        return True

    monkeypatch.setattr(main_module, "database_is_ready", ready)
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readiness_returns_service_unavailable_when_database_is_down(monkeypatch) -> None:
    async def not_ready() -> bool:
        return False

    monkeypatch.setattr(main_module, "database_is_ready", not_ready)
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "dependency": "database"}


def test_request_id_is_returned_and_invalid_values_are_replaced() -> None:
    response = client.get("/health/live", headers={"X-Request-ID": "trace-123"})
    assert response.headers["X-Request-ID"] == "trace-123"

    invalid = client.get("/health/live", headers={"X-Request-ID": "bad value\n"})
    assert invalid.status_code == 200
    assert invalid.headers["X-Request-ID"] != "bad value\n"
    assert len(invalid.headers["X-Request-ID"]) == 36
