"""
app/services/ingestion/website_extractor.py – Website content extraction and cleaning.

Integrates with existing Crawl4AI website scraper and SSRF URL security validator.
Cleans boilerplate, navigation, and repeated footers to prepare clean markdown for chunking.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from app.security.url_validation import URLValidationError, validate_redirect_url
from app.services.website_scraper import CrawledPage, CrawlResult, crawl_website

logger = logging.getLogger(__name__)

# Boilerplate patterns to remove from scraped markdown
BOILERPLATE_PATTERNS = [
    re.compile(r"Accept(?:\s+all)?\s+cookies?.*", re.IGNORECASE),
    re.compile(r"This\s+website\s+uses\s+cookies?.*", re.IGNORECASE),
    re.compile(r"Privacy\s+Policy\s+\|\s+Terms\s+of\s+Service.*", re.IGNORECASE),
    re.compile(r"©\s*\d{4}.*All\s+rights?\s+reserved\.?", re.IGNORECASE),
]


def clean_scraped_markdown(markdown_text: str) -> str:
    """Strip cookie banners, navigation boilerplate, and repeated whitespace."""
    if not markdown_text:
        return ""

    lines = markdown_text.splitlines()
    cleaned_lines = []

    for line in lines:
        s = line.strip()
        # Check against boilerplate filters
        if any(pat.search(s) for pat in BOILERPLATE_PATTERNS):
            continue
        cleaned_lines.append(line)

    result = "\n".join(cleaned_lines)
    # Collapse 3+ consecutive newlines to double newlines
    result = re.sub(r"\n{3,}", "\n\n", result).strip()
    return result


def extract_website_pages(
    start_url: str,
    source_id: str,
    tenant_id: str,
) -> CrawlResult:
    """
    Safely crawl website pages with SSRF validation, returning structured crawled pages.
    Validates start_url before initiating any connection.
    """
    # Enforce SSRF validation
    validate_redirect_url(start_url)

    logger.info("Starting website extraction for url %s (source=%s)", start_url, source_id)
    crawl_result = crawl_website(start_url, source_id, tenant_id)

    # Clean markdown on each crawled page
    for page in crawl_result.pages:
        if page.markdown:
            page.markdown = clean_scraped_markdown(page.markdown)

    return crawl_result
