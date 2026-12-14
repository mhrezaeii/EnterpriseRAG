import pytest
from pydantic import ValidationError

from app.schemas.collections import CollectionCreate


def test_collection_slug_is_normalized_format() -> None:
    payload = CollectionCreate(name="Policies", slug="company-policies")
    assert payload.slug == "company-policies"


@pytest.mark.parametrize("slug", ["Bad Slug", "UPPER", "-leading", "trailing-", "two--hyphens"])
def test_collection_slug_rejects_invalid_values(slug: str) -> None:
    with pytest.raises(ValidationError):
        CollectionCreate(name="Policies", slug=slug)
