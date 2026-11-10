"""app/schemas/document.py – Pydantic schemas for document upload endpoints."""

from __future__ import annotations

import uuid
from pydantic import BaseModel


class DocumentUploadResponse(BaseModel):
    source_id: uuid.UUID
    job_id: uuid.UUID
    status: str
    filename: str
