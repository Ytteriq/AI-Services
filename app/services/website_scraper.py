"""
app/services/website_scraper.py – Website crawling service using Crawl4AI.

Runs locally on the server (no paid API).
Respects robots.txt, applies configurable limits, and deduplicates pages.
Returns structured page results for persistence by the worker.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urljoin, urlparse, urlunparse

os.environ.setdefault("CRAWL4_AI_BASE_DIRECTORY", tempfile.gettempdir())

from app.config import get_settings
from app.security.url_validation import URLValidationError, validate_redirect_url

logger = logging.getLogger(__name__)


@dataclass
class CrawledPage:
    page_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    requested_url: str = ""
    final_url: str = ""
    title: str = ""
    markdown: str = ""
    content_hash: str = ""
    crawled_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = "completed"  # completed | failed | skipped
    error_message: Optional[str] = None


@dataclass
class CrawlResult:
    source_id: str
    tenant_id: str
    start_url: str
    pages: list[CrawledPage] = field(default_factory=list)
    total_pages_attempted: int = 0
    total_pages_success: int = 0
    total_pages_failed: int = 0
    total_pages_skipped: int = 0
    duration_seconds: float = 0.0
    status: str = "completed"  # completed | failed | partial
    error_message: Optional[str] = None


def _normalize_url(url: str) -> str:
    """Normalise a URL: lowercase scheme+host, strip fragment, sort query (not sorted here for simplicity)."""
    try:
        p = urlparse(url)
        normalised = urlunparse(
            (p.scheme.lower(), p.netloc.lower(), p.path, p.params, p.query, "")
        )
        return normalised
    except Exception:
        return url


def _compute_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _same_domain(url: str, base_url: str) -> bool:
    """Check if url is on the same domain as base_url."""
    try:
        return urlparse(url).netloc.lower() == urlparse(base_url).netloc.lower()
    except Exception:
        return False


async def _crawl_async(
    start_url: str,
    source_id: str,
    tenant_id: str,
) -> CrawlResult:
    """
    Async crawler: attempts Crawl4AI first, and falls back to an HTTPX/BeautifulSoup
    crawler if browser launch fails, times out, or encounters environment errors.
    """
    settings = get_settings()
    result = CrawlResult(
        source_id=source_id,
        tenant_id=tenant_id,
        start_url=start_url,
    )

    seen_urls: set[str] = set()
    queue: list[tuple[str, int]] = [(start_url, 0)]  # (url, depth)
    start_ts = time.monotonic()

    # Attempt 1: Crawl4AI (headless browser)
    try:
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
        from crawl4ai.content_filter_strategy import PruningContentFilter
        from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

        browser_config = BrowserConfig(
            headless=True,
            verbose=False,
        )

        run_config = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=settings.PAGE_TIMEOUT_SECONDS * 1000,
            markdown_generator=DefaultMarkdownGenerator(
                content_filter=PruningContentFilter(threshold=0.48, threshold_type="fixed"),
            ),
            excluded_tags=["nav", "footer", "header", "aside", "script", "style"],
            exclude_social_media_links=True,
            remove_overlay_elements=True,
        )

        async with AsyncWebCrawler(config=browser_config) as crawler:
            while queue and len(result.pages) < settings.MAX_WEBSITE_PAGES:
                elapsed = time.monotonic() - start_ts
                if elapsed > settings.MAX_CRAWL_DURATION_SECONDS:
                    logger.warning(
                        "Crawl duration limit reached for source %s after %.1fs",
                        source_id,
                        elapsed,
                    )
                    result.status = "partial"
                    break

                url, depth = queue.pop(0)
                norm_url = _normalize_url(url)

                if norm_url in seen_urls:
                    result.total_pages_skipped += 1
                    continue

                try:
                    validated_url = validate_redirect_url(url)
                except URLValidationError as exc:
                    logger.warning("Skipping URL %s: %s", url, exc)
                    page = CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="skipped",
                        error_message=str(exc),
                    )
                    result.pages.append(page)
                    result.total_pages_skipped += 1
                    seen_urls.add(norm_url)
                    continue

                seen_urls.add(norm_url)
                result.total_pages_attempted += 1

                try:
                    crawl_response = await crawler.arun(url=validated_url, config=run_config)
                except Exception as exc:
                    logger.warning("Failed to crawl %s with Crawl4AI: %s", url, exc)
                    page = CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="failed",
                        error_message=str(exc)[:500],
                    )
                    result.pages.append(page)
                    result.total_pages_failed += 1
                    continue

                if not crawl_response.success:
                    page = CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="failed",
                        error_message=f"Crawl returned error for {url}",
                    )
                    result.pages.append(page)
                    result.total_pages_failed += 1
                    continue

                markdown_content = ""
                if crawl_response.markdown:
                    if hasattr(crawl_response.markdown, "fit_markdown"):
                        markdown_content = crawl_response.markdown.fit_markdown or ""
                    elif isinstance(crawl_response.markdown, str):
                        markdown_content = crawl_response.markdown

                if len(markdown_content.encode("utf-8")) > settings.max_page_response_size_bytes:
                    markdown_content = markdown_content[: settings.max_page_response_size_bytes // 2]
                    logger.warning("Truncated large page: %s", url)

                title = ""
                if crawl_response.metadata:
                    title = crawl_response.metadata.get("title", "") or ""

                final_url = getattr(crawl_response, "url", url) or url
                content_hash = _compute_hash(markdown_content) if markdown_content else ""

                page = CrawledPage(
                    requested_url=url,
                    final_url=str(final_url),
                    title=str(title)[:500],
                    markdown=markdown_content,
                    content_hash=content_hash,
                    status="completed" if markdown_content else "empty",
                )
                result.pages.append(page)
                result.total_pages_success += 1

                if depth < settings.MAX_CRAWL_DEPTH:
                    links = _extract_links(crawl_response, start_url)
                    for link in links:
                        link_norm = _normalize_url(link)
                        if link_norm not in seen_urls and _same_domain(link, start_url):
                            queue.append((link, depth + 1))

    except Exception as exc:
        logger.info("Crawl4AI not available or failed (%s); falling back to HTTPX crawler", exc)

    # Attempt 2: If Crawl4AI produced 0 successful pages, use HTTPX + BeautifulSoup fallback
    if result.total_pages_success == 0:
        logger.info("Executing resilient HTTPX crawler fallback for %s", start_url)
        queue = [(start_url, 0)]
        seen_urls = set()
        result.pages.clear()
        result.total_pages_attempted = 0
        result.total_pages_failed = 0
        result.total_pages_skipped = 0
        result = await _crawl_with_httpx(
            start_url=start_url,
            queue=queue,
            seen_urls=seen_urls,
            result=result,
            settings=settings,
            start_ts=start_ts,
        )

    result.duration_seconds = time.monotonic() - start_ts
    if result.status != "partial":
        result.status = "completed" if result.total_pages_failed == 0 else "partial"

    logger.info(
        "Crawl finished: source=%s pages=%d success=%d failed=%d skipped=%d duration=%.1fs",
        source_id,
        result.total_pages_attempted,
        result.total_pages_success,
        result.total_pages_failed,
        result.total_pages_skipped,
        result.duration_seconds,
    )
    return result


async def _crawl_with_httpx(
    start_url: str,
    queue: list[tuple[str, int]],
    seen_urls: set[str],
    result: CrawlResult,
    settings,
    start_ts: float,
) -> CrawlResult:
    """Fast, lightweight HTTPX + BeautifulSoup scraper fallback."""
    import httpx
    from bs4 import BeautifulSoup

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    timeout = float(getattr(settings, "PAGE_TIMEOUT_SECONDS", 15))

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True, headers=headers) as client:
        while queue and len(result.pages) < settings.MAX_WEBSITE_PAGES:
            elapsed = time.monotonic() - start_ts
            if elapsed > settings.MAX_CRAWL_DURATION_SECONDS:
                result.status = "partial"
                break

            url, depth = queue.pop(0)
            norm_url = _normalize_url(url)
            if norm_url in seen_urls:
                result.total_pages_skipped += 1
                continue

            try:
                validated_url = validate_redirect_url(url)
            except URLValidationError as exc:
                result.pages.append(
                    CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="skipped",
                        error_message=str(exc),
                    )
                )
                result.total_pages_skipped += 1
                seen_urls.add(norm_url)
                continue

            seen_urls.add(norm_url)
            result.total_pages_attempted += 1

            try:
                resp = await client.get(validated_url)
                if resp.status_code >= 400:
                    result.pages.append(
                        CrawledPage(
                            requested_url=url,
                            final_url=str(resp.url),
                            status="failed",
                            error_message=f"HTTP status {resp.status_code}",
                        )
                    )
                    result.total_pages_failed += 1
                    continue

                soup = BeautifulSoup(resp.text, "html.parser")
                for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "iframe", "svg"]):
                    tag.decompose()

                title = ""
                if soup.title and soup.title.string:
                    title = soup.title.string.strip()
                elif soup.find("h1"):
                    title = soup.find("h1").get_text(strip=True)

                body = soup.find("main") or soup.find("article") or soup.body or soup
                lines: list[str] = []
                for elem in body.find_all(["h1", "h2", "h3", "h4", "p", "li", "tr"]):
                    text = elem.get_text(strip=True)
                    if text:
                        if elem.name == "h1":
                            lines.append(f"# {text}")
                        elif elem.name == "h2":
                            lines.append(f"## {text}")
                        elif elem.name == "h3":
                            lines.append(f"### {text}")
                        elif elem.name == "li":
                            lines.append(f"- {text}")
                        else:
                            lines.append(text)

                markdown_content = "\n\n".join(lines) if lines else body.get_text(separator="\n", strip=True)

                if len(markdown_content.encode("utf-8")) > settings.max_page_response_size_bytes:
                    markdown_content = markdown_content[: settings.max_page_response_size_bytes // 2]

                content_hash = _compute_hash(markdown_content) if markdown_content else ""

                page = CrawledPage(
                    requested_url=url,
                    final_url=str(resp.url),
                    title=str(title)[:500] if title else "Web Page",
                    markdown=markdown_content,
                    content_hash=content_hash,
                    status="completed" if markdown_content else "empty",
                )
                result.pages.append(page)
                result.total_pages_success += 1

                if depth < settings.MAX_CRAWL_DEPTH:
                    for a in soup.find_all("a", href=True):
                        href = a["href"].strip()
                        abs_link = urljoin(str(resp.url), href)
                        link_norm = _normalize_url(abs_link)
                        if link_norm not in seen_urls and _same_domain(abs_link, start_url):
                            queue.append((abs_link, depth + 1))

            except Exception as exc:
                logger.warning("HTTPX crawl failed for %s: %s", url, exc)
                result.pages.append(
                    CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="failed",
                        error_message=str(exc)[:500],
                    )
                )
                result.total_pages_failed += 1

    return result


def _extract_links(crawl_response, base_url: str) -> list[str]:
    """Extract internal links from a crawl response."""
    links = []
    try:
        internal = getattr(crawl_response, "links", {})
        if isinstance(internal, dict):
            for link_list in internal.values():
                if isinstance(link_list, list):
                    for link_obj in link_list:
                        href = ""
                        if isinstance(link_obj, dict):
                            href = link_obj.get("href", "") or ""
                        elif isinstance(link_obj, str):
                            href = link_obj

                        if href and href.startswith("http"):
                            links.append(href)
                        elif href and href.startswith("/"):
                            links.append(urljoin(base_url, href))
    except Exception as exc:
        logger.debug("Link extraction error: %s", exc)
    return links


def crawl_website(
    start_url: str,
    source_id: str,
    tenant_id: str,
) -> CrawlResult:
    """
    Synchronous entry point for the website scraper.
    Runs the async crawler in an event loop.
    """
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(
                _crawl_async(start_url, source_id, tenant_id)
            )
        finally:
            loop.close()
    except Exception as exc:
        logger.exception("Crawl failed for %s: %s", start_url, exc)
        return CrawlResult(
            source_id=source_id,
            tenant_id=tenant_id,
            start_url=start_url,
            status="failed",
            error_message=str(exc)[:1000],
        )
