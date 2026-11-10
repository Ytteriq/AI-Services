"""app/schemas/website.py – Pydantic schemas for website ingestion endpoints."""

from __future__ import annotations

import uuid
from pydantic import BaseModel, Field, HttpUrl


class WebsiteSubmitRequest(BaseModel):
    url: str = Field(
        ...,
        min_length=7,
        max_length=2048,
        description="The website URL to crawl and ingest.",
    )


class WebsiteSubmitResponse(BaseModel):
    source_id: uuid.UUID
    job_id: uuid.UUID
    status: str
    message: str
