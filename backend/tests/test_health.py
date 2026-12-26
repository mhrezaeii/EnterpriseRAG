from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app

client = TestClient(app)


def _mock_engine(applied_heads: list[str], statements: list[str]):
    class Result:
        def scalars(self):
            return SimpleNamespace(all=lambda: applied_heads)

    class Connection:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def execute(self, statement):
            statements.append(str(statement))
            if str(statement) == "SELECT version_num FROM alembic_version":
                return Result()
            return None

    class Engine:
        def connect(self):
            return Connection()

    return Engine()




def test_migration_heads_include_current_auth_version_revision() -> None:
    from app.core.health import migration_heads

    assert migration_heads() == {"0011_user_auth_version"}


@pytest.mark.asyncio
async def test_database_readiness_checks_database_and_migration_heads(monkeypatch) -> None:
    from app.core import health

    statements: list[str] = []
    monkeypatch.setattr(health, "engine", _mock_engine(["0011_user_auth_version"], statements))
    monkeypatch.setattr(health, "migration_heads", lambda: {"0011_user_auth_version"})

    assert await health.database_is_ready() is True
    assert statements == ["SELECT 1", "SELECT version_num FROM alembic_version"]


@pytest.mark.asyncio
async def test_database_readiness_fails_when_migrations_are_out_of_date(monkeypatch) -> None:
    from app.core import health

    statements: list[str] = []
    monkeypatch.setattr(health, "engine", _mock_engine(["0010_audit_events"], statements))
    monkeypatch.setattr(health, "migration_heads", lambda: {"0011_user_auth_version"})

    assert await health.database_is_ready() is False


@pytest.mark.asyncio
async def test_database_readiness_returns_false_on_sqlalchemy_error(monkeypatch) -> None:
    from sqlalchemy.exc import OperationalError

    from app.core import health

    class Connection:
        async def __aenter__(self):
            raise OperationalError("SELECT 1", {}, Exception("database unavailable"))

        async def __aexit__(self, *args):
            return None

    class Engine:
        def connect(self):
            return Connection()

    monkeypatch.setattr(health, "engine", Engine())
    assert await health.database_is_ready() is False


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

    invalid = client.get("/health/live", headers={"X-Request-ID": "bad value\\n"})
    assert invalid.status_code == 200
    assert invalid.headers["X-Request-ID"] != "bad value\\n"
    assert len(invalid.headers["X-Request-ID"]) == 36


def test_cors_preflight_allows_configured_frontend_origin() -> None:
    response = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
