from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.collections import CollectionRepository
from app.schemas.collections import CollectionCreate


class CollectionService:
    def __init__(self, repository: CollectionRepository | None = None) -> None:
        self.repository = repository or CollectionRepository()

    async def create(self, session: AsyncSession, *, tenant_id, payload: CollectionCreate):
        try:
            collection = await self.repository.create(
                session,
                tenant_id=tenant_id,
                name=payload.name,
                slug=payload.slug,
                description=payload.description,
            )
            await session.commit()
            await session.refresh(collection)
            return collection
        except IntegrityError as exc:
            await session.rollback()
            raise ValueError("A collection with this slug already exists for this tenant") from exc

    async def list(self, session: AsyncSession, *, tenant_id):
        return await self.repository.list_for_tenant(session, tenant_id=tenant_id)
