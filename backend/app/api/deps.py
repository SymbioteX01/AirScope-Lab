"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Request

from app.core.config import Settings
from app.ingestion.client import OpenAQAdapter
from app.ingestion.repository import MeasurementRepository
from app.workspace.repository import WorkspaceRepository
from app.workspace.service import ResearchWorkspaceService


def get_app_settings(request: Request) -> Settings:
    """Return active application settings from app state."""
    return request.app.state.settings


def get_openaq_adapter(request: Request) -> OpenAQAdapter:
    """Return the shared OpenAQAdapter instance from app state."""
    return request.app.state.adapter


def get_repository(request: Request) -> MeasurementRepository:
    """Return the shared MeasurementRepository instance from app state."""
    return request.app.state.repository


def get_workspace_repository(request: Request) -> WorkspaceRepository:
    """Return the shared WorkspaceRepository instance from app state."""
    return request.app.state.workspace_repository


def get_workspace_service(request: Request) -> ResearchWorkspaceService:
    """Return the shared ResearchWorkspaceService instance from app state."""
    return request.app.state.workspace_service
