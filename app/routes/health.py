"""app/routes/health.py – Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import check_db_connection, get_db

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
def health_check():
    """Returns 200 OK when the application is running."""
    return {"status": "ok"}


@router.get("/health/ready", summary="Readiness check")
def readiness_check():
    """
    Returns 200 if the application can serve traffic (DB reachable).
    Does NOT expose sensitive connection details.
    """
    db_ok = check_db_connection()
    return {
        "status": "ready" if db_ok else "not_ready",
        "database": "connected" if db_ok else "unreachable",
    }
