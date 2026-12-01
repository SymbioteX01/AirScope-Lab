"""Reproducible Research Workspace CRUD and execution endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query, status

from app.api.deps import get_workspace_repository, get_workspace_service
from app.core.exceptions import ResourceNotFoundError, ValidationInputError
from app.ingestion.schemas import APIEnvelope
from app.workspace.repository import WorkspaceRepository
from app.workspace.schemas import (
    ResearchRunRecord,
    WorkspaceCreate,
    WorkspaceRecord,
    WorkspaceUpdate,
)
from app.workspace.service import ResearchWorkspaceService

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.post(
    "",
    response_model=APIEnvelope[WorkspaceRecord],
    status_code=status.HTTP_201_CREATED,
)
def create_workspace(
    payload: Annotated[WorkspaceCreate, Body()],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
) -> APIEnvelope[WorkspaceRecord]:
    """Create and persist a reproducible research workspace configuration."""
    created = repo.create_workspace(payload)
    return APIEnvelope(data=created)


@router.get("", response_model=APIEnvelope[list[WorkspaceRecord]])
def list_workspaces(
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> APIEnvelope[list[WorkspaceRecord]]:
    """List saved research workspaces ordered by most recently updated."""
    return APIEnvelope(data=repo.list_workspaces(limit=limit))


@router.get("/{workspace_id}", response_model=APIEnvelope[WorkspaceRecord])
def get_workspace(
    workspace_id: Annotated[str, Path(min_length=8, max_length=64)],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
) -> APIEnvelope[WorkspaceRecord]:
    """Fetch a single saved workspace by ID."""
    ws = repo.get_workspace(workspace_id)
    if ws is None:
        raise ResourceNotFoundError(f"Workspace '{workspace_id}' not found.")
    return APIEnvelope(data=ws)


@router.patch("/{workspace_id}", response_model=APIEnvelope[WorkspaceRecord])
def update_workspace(
    workspace_id: Annotated[str, Path(min_length=8, max_length=64)],
    payload: Annotated[WorkspaceUpdate, Body()],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
) -> APIEnvelope[WorkspaceRecord]:
    """Update an existing research workspace configuration."""
    try:
        updated = repo.update_workspace(workspace_id, payload)
    except ValueError as exc:
        raise ValidationInputError(str(exc)) from exc
    if updated is None:
        raise ResourceNotFoundError(f"Workspace '{workspace_id}' not found.")
    return APIEnvelope(data=updated)


@router.delete("/{workspace_id}", response_model=APIEnvelope[dict[str, object]])
def delete_workspace(
    workspace_id: Annotated[str, Path(min_length=8, max_length=64)],
    repo: Annotated[WorkspaceRepository, Depends(get_workspace_repository)],
) -> APIEnvelope[dict[str, object]]:
    """Delete a saved workspace while keeping immutable historical run snapshots."""
    deleted = repo.delete_workspace(workspace_id)
    if not deleted:
        raise ResourceNotFoundError(f"Workspace '{workspace_id}' not found.")
    return APIEnvelope(data={"deleted": True, "workspace_id": workspace_id})


@router.post("/{workspace_id}/run", response_model=APIEnvelope[ResearchRunRecord])
def run_workspace(
    workspace_id: Annotated[str, Path(min_length=8, max_length=64)],
    service: Annotated[ResearchWorkspaceService, Depends(get_workspace_service)],
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    max_pages: Annotated[int, Query(ge=1, le=20)] = 1,
) -> APIEnvelope[ResearchRunRecord]:
    """Execute a reproducible research run from a saved workspace configuration."""
    run = service.execute_from_workspace(workspace_id, limit=limit, max_pages=max_pages)
    return APIEnvelope(data=run, provenance=run.provenance)
