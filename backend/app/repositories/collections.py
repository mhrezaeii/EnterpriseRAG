import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import Collection


class CollectionRepository:
    async def create(
        self, session: AsyncSession, *, tenant_id: uuid.UUID, name: str, slug: str, description: str | None = None
    ) -> Collection:
        collection = Collection(tenant_id=tenant_id, name=name, slug=slug, description=description)
        session.add(collection)
        await session.flush()
        return collection

    async def get_by_id(
        self, session: AsyncSession, *, tenant_id: uuid.UUID, collection_id: uuid.UUID
    ) -> Collection | None:
        statement = select(Collection).where(
            Collection.tenant_id == tenant_id,
            Collection.id == collection_id,
        )
        return await session.scalar(statement)

    async def list_for_tenant(self, session: AsyncSession, *, tenant_id: uuid.UUID) -> list[Collection]:
        statement = select(Collection).where(Collection.tenant_id == tenant_id).order_by(Collection.created_at.desc())
        result = await session.scalars(statement)
        return list(result.all())
