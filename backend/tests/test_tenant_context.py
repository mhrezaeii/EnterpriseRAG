import asyncio\n\nimport pytest
from fastapi import HTTPException

from app.api.dependencies import get_tenant_context


@pytest.mark.asyncio
async def test_tenant_context_requires_identity_headers() -> None:
    with pytest.raises(HTTPException) as error:
        await get_tenant_context()
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_tenant_context_rejects_malformed_uuid() -> None:
    with pytest.raises(HTTPException) as error:
        await get_tenant_context(x_tenant_id="bad", x_user_id="bad")
    assert error.value.status_code == 401
