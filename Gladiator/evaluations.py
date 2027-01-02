"""Admin-only evaluation and saved-report endpoints."""
import subprocess
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from shero_backend.api.routes.admin import current_admin
from shero_backend.api.routes.auth import AuthContext
from shero_backend.rag_eval.runner import REPORTS_DIR
from shero_backend.schemas.evaluations import EvaluationRequest
from shero_backend.services import evaluation_service

router = APIRouter(prefix="/admin/evaluations", tags=["admin evaluations"])
def _reports():
    """Read reports from the configured directory."""
    return evaluation_service.list_reports(REPORTS_DIR)


@router.post("/run")
def run_evaluation(request: EvaluationRequest, auth: Annotated[AuthContext, Depends(current_admin)]):
    try:
        return evaluation_service.run_evaluation(request.kind, REPORTS_DIR, subprocess.run)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(504, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get("/reports")
def list_reports(auth: Annotated[AuthContext, Depends(current_admin)]):
    return _reports()


@router.get("/reports/latest")
def latest_report(auth: Annotated[AuthContext, Depends(current_admin)]):
    reports = _reports()
    if not reports:
        raise HTTPException(404, "No evaluation reports found")
    return reports[0]
