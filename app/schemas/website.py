"""app/schemas/website.py – Pydantic schemas for website ingestion endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, Field, field_validator


class WebsiteSubmitRequest(BaseModel):
    url: str = Field(
        ...,
        min_length=7,
        max_length=2048,
        description="The website URL to crawl and ingest.",
        examples=["https://example.com"],
    )
    crawl_entire_website: bool = Field(
        default=False,
        description="Whether to follow internal links and crawl beyond the single landing page.",
    )
    max_pages: int = Field(
        default=7,
        ge=1,
        le=7,
        description="Maximum number of pages to discover and ingest (default: 7, hard limit: 7).",
    )
    max_depth: int = Field(
        default=2,
        ge=0,
        le=2,
        description="Maximum crawl link depth from the starting URL (default: 2, hard limit: 2).",
    )
    include_subpages: bool = Field(
        default=True,
        description="Whether to discover and include sub-paths and child pages.",
    )
    respect_robots_txt: bool = Field(
        default=True,
        description="Whether to obey disallow directives in robots.txt.",
    )

    @field_validator("max_pages", mode="before")
    @classmethod
    def enforce_max_pages(cls, v):
        if v is None:
            return 7
        try:
            val = int(v)
            return min(max(val, 1), 7)
        except (ValueError, TypeError):
            return 7

    @field_validator("max_depth", mode="before")
    @classmethod
    def enforce_max_depth(cls, v):
        if v is None:
            return 2
        try:
            val = int(v)
            return min(max(val, 0), 2)
        except (ValueError, TypeError):
            return 2


class WebsiteSubmitResponse(BaseModel):
    source_id: uuid.UUID
    job_id: uuid.UUID
    status: str
    message: str


class SourcePageSummary(BaseModel):
    id: uuid.UUID
    page_url: str
    final_url: Optional[str] = None
    title: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    crawled_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class WebsiteCrawlStatusResponse(BaseModel):
    source_id: uuid.UUID
    knowledge_base_id: uuid.UUID
    source_url: str
    status: str  # pending | processing | completed | failed
    job_id: Optional[uuid.UUID] = None
    job_status: Optional[str] = None
    pages_discovered: int = 0
    pages_completed: int = 0
    pages_failed: int = 0
    pages_skipped: int = 0
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    pages: List[SourcePageSummary] = Field(default_factory=list)


class SourcePageListResponse(BaseModel):
    items: List[SourcePageSummary]
    total: int
