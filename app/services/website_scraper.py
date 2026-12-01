"""
app/services/website_scraper.py – High-performance, SSRF-protected website scraping and crawling service.

Features:
- Controlled internal-domain crawling with configurable depth and page limits.
- SSRF protection: validates every URL and every redirect hop against forbidden IP ranges.
- Content-type validation: skips binary, image, audio, and video files.
- Robots.txt support using urllib.robotparser.
- Sitemap.xml discovery.
- Structured Markdown extraction: extracts title, hierarchical headings (#, ##, ###),
  paragraphs, bullet lists, markdown tables, and key links.
- Cleans away navigation menus, footers, headers, advertisements, scripts, and styles.
- Resilient async HTTPX implementation with timeout and crawl duration bounds.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
import urllib.robotparser
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse, urlunparse
import xml.etree.ElementTree as ET

import httpx
from bs4 import BeautifulSoup, Tag

from app.config import get_settings
from app.security.url_validation import URLValidationError, validate_redirect_url, validate_url

logger = logging.getLogger(__name__)

# Permitted HTML / text mime types
ALLOWED_CONTENT_TYPES = (
    "text/html",
    "application/xhtml+xml",
    "text/plain",
)

# Common binary / media extensions to skip immediately
BINARY_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".ico",
    ".pdf", ".zip", ".tar", ".gz", ".rar", ".7z",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".wmv",
    ".exe", ".dmg", ".iso", ".bin", ".apk",
    ".css", ".js", ".json", ".xml",
)


@dataclass
class CrawledPage:
    page_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    requested_url: str = ""
    final_url: str = ""
    title: str = ""
    markdown: str = ""
    content_hash: str = ""
    crawled_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = "completed"  # completed | failed | skipped | empty
    error_message: Optional[str] = None


@dataclass
class CrawlResult:
    source_id: str
    tenant_id: str
    start_url: str
    pages: List[CrawledPage] = field(default_factory=list)
    total_pages_attempted: int = 0
    total_pages_success: int = 0
    total_pages_failed: int = 0
    total_pages_skipped: int = 0
    duration_seconds: float = 0.0
    status: str = "completed"  # completed | failed | partial
    error_message: Optional[str] = None


def normalize_url(url: str) -> str:
    """Normalise URL: lowercase scheme and host, strip fragments and trailing slashes."""
    try:
        p = urlparse(url)
        path = p.path.rstrip("/") if p.path != "/" else "/"
        return urlunparse(
            (p.scheme.lower(), p.netloc.lower(), path, p.params, p.query, "")
        )
    except Exception:
        return url.strip()


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_same_domain(url: str, base_url: str) -> bool:
    """Verify that url belongs to the exact same host/domain as base_url."""
    try:
        p1 = urlparse(url)
        p2 = urlparse(base_url)
        return p1.netloc.lower() == p2.netloc.lower()
    except Exception:
        return False


def is_subpath(url: str, base_url: str) -> bool:
    """Verify that url is a child path under base_url."""
    try:
        p1 = urlparse(url)
        p2 = urlparse(base_url)
        if p1.netloc.lower() != p2.netloc.lower():
            return False
        base_path = p2.path.rstrip("/")
        if not base_path or base_path == "/":
            return True
        return p1.path.startswith(base_path)
    except Exception:
        return False


async def fetch_robots_parser(
    start_url: str,
    client: httpx.AsyncClient,
    timeout: float,
) -> Optional[urllib.robotparser.RobotFileParser]:
    """Fetch and parse robots.txt if available."""
    try:
        p = urlparse(start_url)
        robots_url = f"{p.scheme}://{p.netloc}/robots.txt"
        safe_robots_url = validate_redirect_url(robots_url)
        resp = await client.get(safe_robots_url, timeout=timeout)
        if resp.status_code == 200 and resp.text:
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(resp.text.splitlines())
            return rp
    except Exception as exc:
        logger.debug("Robots.txt check skipped for %s: %s", start_url, exc)
    return None


async def discover_sitemap_urls(
    start_url: str,
    client: httpx.AsyncClient,
    timeout: float,
) -> List[str]:
    """Attempt to discover internal URLs from sitemap.xml."""
    discovered: List[str] = []
    try:
        p = urlparse(start_url)
        sitemap_url = f"{p.scheme}://{p.netloc}/sitemap.xml"
        safe_sitemap_url = validate_redirect_url(sitemap_url)
        resp = await client.get(safe_sitemap_url, timeout=timeout)
        if resp.status_code == 200 and "xml" in resp.headers.get("content-type", "").lower():
            root = ET.fromstring(resp.content)
            # Standard XML sitemap namespaces
            for elem in root.iter():
                if elem.tag.endswith("loc") and elem.text:
                    loc = elem.text.strip()
                    if is_same_domain(loc, start_url):
                        discovered.append(loc)
    except Exception as exc:
        logger.debug("Sitemap discovery skipped for %s: %s", start_url, exc)
    return discovered


def html_to_structured_markdown(html_content: str, base_url: str) -> Tuple[str, str, List[str]]:
    """
    Parse HTML with BeautifulSoup into clean, structured Markdown.
    Extracts:
    - Page Title
    - Structured Markdown (Headings, Paragraphs, Lists, Tables)
    - Extracted internal links
    """
    soup = BeautifulSoup(html_content, "html.parser")

    # 1. Remove non-content and layout tags
    for tag in soup(
        [
            "script",
            "style",
            "nav",
            "footer",
            "header",
            "aside",
            "noscript",
            "iframe",
            "svg",
            "form",
            "button",
            "input",
            "select",
            "dialog",
        ]
    ):
        tag.decompose()

    # 2. Extract Title
    title = ""
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = str(og_title["content"]).strip()
    elif soup.title and soup.title.string:
        title = soup.title.string.strip()
    elif soup.find("h1"):
        title = soup.find("h1").get_text(strip=True)

    # 3. Discover links before destroying the tree
    links: List[str] = []
    for a in soup.find_all("a", href=True):
        raw_href = a["href"].strip()
        if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        abs_link = urljoin(base_url, raw_href)
        links.append(abs_link)

    # 4. Scope content extraction to main content containers if present
    content_root: Tag = (
        soup.find("main")
        or soup.find("article")
        or soup.find("div", class_=re.compile(r"(content|main|article|body)", re.I))
        or soup.body
        or soup
    )

    lines: List[str] = []

    # 5. Extract structured text preserving hierarchy
    for elem in content_root.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table", "blockquote"]):
        tag_name = elem.name

        if tag_name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag_name[1])
            prefix = "#" * level
            text = elem.get_text(strip=True)
            if text:
                lines.append(f"{prefix} {text}")

        elif tag_name == "p":
            text = elem.get_text(strip=True)
            if text:
                lines.append(text)

        elif tag_name in ("ul", "ol"):
            for li in elem.find_all("li", recursive=False):
                li_text = li.get_text(strip=True)
                if li_text:
                    lines.append(f"- {li_text}")

        elif tag_name == "blockquote":
            b_text = elem.get_text(strip=True)
            if b_text:
                lines.append(f"> {b_text}")

        elif tag_name == "table":
            # Convert table to clean Markdown table
            rows = elem.find_all("tr")
            if rows:
                table_lines = []
                headers_found = False
                for row_idx, tr in enumerate(rows):
                    cells = tr.find_all(["th", "td"])
                    cell_texts = [c.get_text(strip=True).replace("|", "/") for c in cells]
                    if not any(cell_texts):
                        continue
                    table_lines.append("| " + " | ".join(cell_texts) + " |")
                    if row_idx == 0 and tr.find("th"):
                        table_lines.append("| " + " | ".join(["---"] * len(cell_texts)) + " |")
                        headers_found = True

                if table_lines and not headers_found and len(rows) > 1:
                    first_cell_count = len(rows[0].find_all(["th", "td"]))
                    table_lines.insert(1, "| " + " | ".join(["---"] * first_cell_count) + " |")

                if table_lines:
                    lines.append("\n".join(table_lines))

    # Fallback to general text extraction if structure tags were sparse
    if not lines:
        raw_text = content_root.get_text(separator="\n", strip=True)
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]

    markdown_text = "\n\n".join(lines).strip()
    return title, markdown_text, links


async def fetch_page_safely(
    url: str,
    client: httpx.AsyncClient,
    max_redirects: int = 5,
    max_size_bytes: int = 5 * 1024 * 1024,
) -> Tuple[str, str, str]:
    """
    Safely fetch a webpage with strict hop-by-hop SSRF validation.
    Returns:
        Tuple of (html_content, final_url, content_type)
    Raises:
        URLValidationError on any SSRF or redirect violation.
        httpx.HTTPError on network failures.
    """
    current_url = url
    redirect_count = 0

    while True:
        # 1. Re-validate URL and resolve DNS before every hop
        validated_url = validate_redirect_url(current_url)

        # 2. Fetch with manual redirect following
        resp = await client.get(validated_url)

        # 3. Handle redirects securely
        if resp.is_redirect:
            redirect_count += 1
            if redirect_count > max_redirects:
                raise URLValidationError("Too many redirects (exceeded maximum of 5).")

            location = resp.headers.get("location")
            if not location:
                raise URLValidationError("Redirect response missing Location header.")

            # Resolve relative redirect to absolute URL
            current_url = urljoin(current_url, location)
            continue

        # 4. Check status code
        resp.raise_for_status()

        # 5. Check Content-Type
        content_type = resp.headers.get("content-type", "").lower()
        if not any(ct in content_type for ct in ALLOWED_CONTENT_TYPES):
            raise URLValidationError(
                f"Unsupported content type '{content_type}'. Only HTML and text can be ingested."
            )

        # 6. Check response length
        content = resp.text
        if len(resp.content) > max_size_bytes:
            content = content[: max_size_bytes // 2]
            logger.warning("Truncated oversized page: %s", current_url)

        return content, str(resp.url), content_type


async def _crawl_async(
    start_url: str,
    source_id: str,
    tenant_id: str,
    max_pages: Optional[int] = None,
    max_depth: Optional[int] = None,
    include_subpages: bool = True,
    respect_robots_txt: bool = True,
    crawl_entire_website: bool = False,
) -> CrawlResult:
    """
    Execute controlled, SSRF-safe crawling of a website.
    """
    settings = get_settings()

    # Enforce strict system-wide bounds (default 7 pages, default depth 2, hard max cap)
    system_max_pages = min(getattr(settings, "MAX_WEBSITE_PAGES", 7), 7)
    system_max_depth = min(getattr(settings, "MAX_CRAWL_DEPTH", 2), 2)

    if max_pages is not None:
        effective_max_pages = min(max(int(max_pages), 1), system_max_pages)
    else:
        effective_max_pages = system_max_pages if crawl_entire_website else 1

    if max_depth is not None:
        effective_max_depth = min(max(int(max_depth), 0), system_max_depth)
    else:
        effective_max_depth = system_max_depth if crawl_entire_website else 0

    result = CrawlResult(
        source_id=source_id,
        tenant_id=tenant_id,
        start_url=start_url,
    )

    # Initial URL validation
    try:
        norm_start_url = validate_url(start_url)
    except URLValidationError as exc:
        result.status = "failed"
        result.error_message = f"Invalid start URL: {exc}"
        return result

    start_ts = time.monotonic()
    timeout = float(getattr(settings, "PAGE_TIMEOUT_SECONDS", 25))
    max_crawl_duration = float(getattr(settings, "MAX_CRAWL_DURATION_SECONDS", 300))

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 (NexusRAG-Bot/1.0)"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    seen_urls: Set[str] = set()
    queue: List[Tuple[str, int]] = [(norm_start_url, 0)]  # (url, depth)

    # Configure HTTP client with disabled auto-redirects so we validate every redirect hop
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers=headers) as client:
        # 1. Fetch robots.txt if enabled
        robots_parser: Optional[urllib.robotparser.RobotFileParser] = None
        if respect_robots_txt:
            robots_parser = await fetch_robots_parser(norm_start_url, client, timeout)

        # 2. Sitemap discovery if entire website crawl is permitted and depth allows
        if crawl_entire_website and effective_max_pages > 1 and effective_max_depth >= 1:
            sitemap_links = await discover_sitemap_urls(norm_start_url, client, timeout)
            for slink in sitemap_links:
                norm_s = normalize_url(slink)
                if norm_s not in seen_urls:
                    queue.append((slink, 1))

        # 3. Main Crawl Queue Loop
        while queue and len(result.pages) < effective_max_pages:
            elapsed = time.monotonic() - start_ts
            if elapsed > max_crawl_duration:
                logger.warning(
                    "Crawl duration limit reached for source %s after %.1fs",
                    source_id,
                    elapsed,
                )
                result.status = "partial"
                break

            url, depth = queue.pop(0)

            # Strict depth bound: never crawl any URL at depth greater than effective_max_depth
            if depth > effective_max_depth:
                continue

            norm_url = normalize_url(url)

            if norm_url in seen_urls:
                continue

            # Check binary extensions to avoid unnecessary HTTP requests
            parsed_path = urlparse(url).path.lower()
            if any(parsed_path.endswith(ext) for ext in BINARY_EXTENSIONS):
                seen_urls.add(norm_url)
                continue

            # Check robots.txt permissions
            if robots_parser is not None and not robots_parser.can_fetch("*", url):
                seen_urls.add(norm_url)
                result.pages.append(
                    CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="skipped",
                        error_message="Disallowed by robots.txt directive.",
                    )
                )
                result.total_pages_skipped += 1
                continue

            seen_urls.add(norm_url)
            result.total_pages_attempted += 1

            # Fetch page safely
            try:
                html_body, final_url, _ = await fetch_page_safely(url=url, client=client)
            except URLValidationError as exc:
                logger.warning("SSRF or validation error for URL %s: %s", url, exc)
                result.pages.append(
                    CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="skipped",
                        error_message=f"Security check failed: {exc}",
                    )
                )
                result.total_pages_skipped += 1
                continue
            except Exception as exc:
                logger.warning("Failed to fetch %s: %s", url, exc)
                result.pages.append(
                    CrawledPage(
                        requested_url=url,
                        final_url=url,
                        status="failed",
                        error_message=str(exc)[:500],
                    )
                )
                result.total_pages_failed += 1
                continue

            # Extract structured markdown & internal links
            try:
                title, markdown_content, extracted_links = html_to_structured_markdown(
                    html_content=html_body,
                    base_url=final_url,
                )
            except Exception as exc:
                logger.warning("HTML parsing error for %s: %s", url, exc)
                result.pages.append(
                    CrawledPage(
                        requested_url=url,
                        final_url=final_url,
                        status="failed",
                        error_message=f"Content parsing error: {exc}",
                    )
                )
                result.total_pages_failed += 1
                continue

            if not markdown_content.strip():
                result.pages.append(
                    CrawledPage(
                        requested_url=url,
                        final_url=final_url,
                        title=title or "Empty Webpage",
                        status="empty",
                        error_message="Page contained no readable text content.",
                    )
                )
                result.total_pages_failed += 1
                continue

            content_hash = compute_content_hash(markdown_content)

            page = CrawledPage(
                requested_url=url,
                final_url=final_url,
                title=title[:500] if title else "Web Page",
                markdown=markdown_content,
                content_hash=content_hash,
                status="completed",
            )
            result.pages.append(page)
            result.total_pages_success += 1

            # Discover and enqueue child links strictly within depth and page limits
            # Depth 0 (start URL) -> enqueues children at depth 1
            # Depth 1 -> enqueues children at depth 2
            # Depth 2 -> stops discovering (pages at depth 3+ are never queued or crawled)
            if (
                len(result.pages) < effective_max_pages
                and (crawl_entire_website or include_subpages)
                and depth < effective_max_depth
            ):
                for link in extracted_links:
                    norm_link = normalize_url(link)
                    if norm_link in seen_urls:
                        continue
                    if not is_same_domain(link, start_url):
                        continue
                    if not include_subpages and not is_subpath(link, start_url):
                        continue
                    queue.append((link, depth + 1))

    result.duration_seconds = time.monotonic() - start_ts
    if result.status != "partial":
        result.status = "completed" if result.total_pages_success > 0 else "failed"

    logger.info(
        "Crawl completed for %s: success=%d, failed=%d, skipped=%d, duration=%.2fs",
        start_url,
        result.total_pages_success,
        result.total_pages_failed,
        result.total_pages_skipped,
        result.duration_seconds,
    )
    return result


def crawl_website(
    start_url: str,
    source_id: str,
    tenant_id: str,
    max_pages: Optional[int] = None,
    max_depth: Optional[int] = None,
    include_subpages: bool = True,
    respect_robots_txt: bool = True,
    crawl_entire_website: bool = False,
) -> CrawlResult:
    """
    Synchronous entry point for website crawler.
    Runs async crawler loop safely.
    """
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(
                _crawl_async(
                    start_url=start_url,
                    source_id=source_id,
                    tenant_id=tenant_id,
                    max_pages=max_pages,
                    max_depth=max_depth,
                    include_subpages=include_subpages,
                    respect_robots_txt=respect_robots_txt,
                    crawl_entire_website=crawl_entire_website,
                )
            )
        finally:
            loop.close()
    except Exception as exc:
        logger.exception("Crawl execution failed for %s: %s", start_url, exc)
        return CrawlResult(
            source_id=source_id,
            tenant_id=tenant_id,
            start_url=start_url,
            status="failed",
            error_message=str(exc)[:1000],
        )
