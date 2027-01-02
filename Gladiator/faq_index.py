"""Admin endpoint for direct FAQ ingestion."""

from typing import Annotated
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException

from shero_backend.api.routes.admin import current_admin
from shero_backend.api.routes.auth import AuthContext
from shero_backend.config.settings import FAQ_CSV_PATH
from shero_backend.services import faq_index_service

router = APIRouter(prefix="/admin/faq-index", tags=["FAQ index"])


@router.post("")
def ingest_faq_csv(csv_content: Annotated[str, Body(media_type="text/csv")],
                   auth: Annotated[AuthContext, Depends(current_admin)]) -> dict:
    """Validate, embed, and immediately replace the shared FAQ index."""
    try:
        return faq_index_service.ingest_csv(csv_content)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/reingest")
def reingest_faq_csv(auth: Annotated[AuthContext, Depends(current_admin)]) -> dict:
    """Rebuild the shared FAQ index from the backend's configured faq.csv."""
    try:
        return faq_index_service.reingest_csv(Path(FAQ_CSV_PATH))
    except OSError as exc:
        raise HTTPException(500, "Configured FAQ CSV could not be read") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
