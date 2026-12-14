import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict


class CollectionGrantCreate(BaseModel):
    user_id: uuid.UUID
    permission: Literal["read", "write", "manage"] = "read"


class CollectionGrantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    collection_id: uuid.UUID
    user_id: uuid.UUID
    permission: str
