"""OpenAQ dataset license metadata endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import get_openaq_adapter
from app.ingestion.client import OpenAQAdapter
from app.ingestion.schemas import APIEnvelope, LicenseMetadata

router = APIRouter(prefix="/licenses", tags=["licenses"])

_MAX_OPENAQ_ID = (1 << 31) - 1


@router.get("", response_model=APIEnvelope[list[LicenseMetadata]])
def list_licenses(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> APIEnvelope[list[LicenseMetadata]]:
    """List OpenAQ v3 data source licenses and redistribution permissions."""
    result = adapter.list_licenses(page=page, limit=limit)
    return APIEnvelope(data=result.items, meta=result.meta, provenance=result.provenance)


@router.get("/{license_id}", response_model=APIEnvelope[LicenseMetadata])
def get_license(
    adapter: Annotated[OpenAQAdapter, Depends(get_openaq_adapter)],
    license_id: Annotated[int, Path(ge=1, le=_MAX_OPENAQ_ID)],
) -> APIEnvelope[LicenseMetadata]:
    """Retrieve license metadata for a specific OpenAQ license ID."""
    result = adapter.get_license(license_id)
    return APIEnvelope(data=result.items, provenance=result.provenance)
