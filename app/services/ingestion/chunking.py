"""
app/services/ingestion/chunking.py – Structure-aware and recursive text chunking.

Features:
- Configurable chunk size (default ~800 chars) and overlap (default ~120 chars).
- Preserves Markdown headings (#, ##, ###) and section titles.
- Preserves PDF page numbers ([Page N] markers).
- Keeps FAQ Q&A blocks and sentence boundaries together where practical.
- Filters empty an
d duplicate chunks.
- Attaches rich provenance metadata to each chunk.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.config import get_settings

PAGE_NUMBER_REGEX = re.compile(r"\[Page\s+(\d+)\]", re.IGNORECASE)
HEADING_REGEX = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


@dataclass
class TextChunk:
    text: str
    chunk_index: int
    char_count: int
    content_hash: str
    page_number: Optional[int] = None
    section_heading: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "chunk_index": self.chunk_index,
            "char_count": self.char_count,
            "content_hash": self.content_hash,
            "page_number": self.page_number,
            "section_heading": self.section_heading,
            "metadata": self.metadata,
        }


def _split_into_sentences(text: str) -> List[str]:
    """Split text into sentences while keeping punctuation attached."""
    # Split on sentence boundaries followed by space or newline
    sentence_end = re.compile(r"(?<=[.!?])\s+")
    parts = sentence_end.split(text.strip())
    return [p.strip() for p in parts if p.strip()]


def _extract_page_and_clean(text: str) -> Tuple[Optional[int], str]:
    """Extract page number from text like '[Page 2]\\nContent' and return clean text."""
    match = PAGE_NUMBER_REGEX.search(text)
    if match:
        try:
            page_num = int(match.group(1))
            cleaned = PAGE_NUMBER_REGEX.sub("", text).strip()
            return page_num, cleaned
        except ValueError:
            pass
    return None, text.strip()


def _extract_heading(text: str) -> Optional[str]:
    """Find the first markdown heading in text."""
    match = HEADING_REGEX.search(text)
    if match:
        return match.group(2).strip()
    return None


def _recursive_split(
    text: str,
    separators: List[str],
    target_size: int,
) -> List[str]:
    """Recursively split text using hierarchy of separators until blocks are <= target_size."""
    if len(text) <= target_size:
        return [text] if text.strip() else []

    if not separators:
        # Fallback to hard split at word or character
        words = text.split(" ")
        chunks = []
        curr = []
        curr_len = 0
        for w in words:
            if curr_len + len(w) + 1 > target_size and curr:
                chunks.append(" ".join(curr))
                curr = [w]
                curr_len = len(w)
            else:
                curr.append(w)
                curr_len += len(w) + 1
        if curr:
            chunks.append(" ".join(curr))
        return chunks

    separator = separators[0]
    sub_separators = separators[1:]

    parts = text.split(separator) if separator else list(text)
    result: List[str] = []

    for part in parts:
        if not part.strip():
            continue
        if len(part) <= target_size:
            result.append(part.strip())
        else:
            result.extend(_recursive_split(part, sub_separators, target_size))

    return result


def chunk_text(
    text: str,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    min_chunk_size: int = 80,
    metadata: Optional[Dict[str, Any]] = None,
) -> List[TextChunk]:
    """
    Split text into structure-aware, overlapping chunks.
    Preserves page boundaries, headings, and sentence integrity where possible.
    """
    if not text or not text.strip():
        return []

    settings = get_settings()
    target_size = chunk_size or settings.CHUNK_SIZE
    overlap = chunk_overlap or settings.CHUNK_OVERLAP
    base_meta = metadata.copy() if metadata else {}

    # Check if text contains page sections (e.g. from PyMuPDF "[Page N]")
    page_splits = re.split(r"(?=\[Page\s+\d+\])", text)
    if len(page_splits) > 1 and page_splits[0].strip() == "":
        page_splits = page_splits[1:]

    raw_units: List[Tuple[Optional[int], Optional[str], str]] = []
    current_heading: Optional[str] = None

    for section in page_splits:
        sec_page, sec_text = _extract_page_and_clean(section)
        # Check for heading
        found_heading = _extract_heading(sec_text)
        if found_heading:
            current_heading = found_heading

        if not sec_text:
            continue

        # Split section into structural units (paragraphs)
        separators = ["\n\n### ", "\n\n## ", "\n\n# ", "\n\n", "\n", ". ", "! ", "? ", " "]
        atomic_blocks = _recursive_split(sec_text, separators, target_size)

        for block in atomic_blocks:
            if not block.strip():
                continue
            h = _extract_heading(block)
            if h:
                current_heading = h
            raw_units.append((sec_page, current_heading, block.strip()))

    # Merge atomic blocks into target_size chunks with overlap
    chunks: List[TextChunk] = []
    seen_hashes: set[str] = set()

    current_text_parts: List[str] = []
    current_len = 0
    current_page: Optional[int] = None
    active_heading: Optional[str] = None
    chunk_idx = 0

    def flush_chunk():
        nonlocal chunk_idx, current_text_parts, current_len, current_page, active_heading
        if not current_text_parts:
            return

        combined_text = "\n\n".join(current_text_parts).strip()
        if not combined_text:
            current_text_parts = []
            current_len = 0
            return

        # Content hash
        chash = hashlib.sha256(combined_text.encode("utf-8")).hexdigest()
        if chash in seen_hashes:
            # Skip exact duplicate chunk
            return
        seen_hashes.add(chash)

        chunk = TextChunk(
            text=combined_text,
            chunk_index=chunk_idx,
            char_count=len(combined_text),
            content_hash=chash,
            page_number=current_page,
            section_heading=active_heading,
            metadata=base_meta.copy(),
        )
        chunks.append(chunk)
        chunk_idx += 1

        # Calculate overlap for next chunk
        if overlap > 0 and len(combined_text) > overlap:
            tail = combined_text[-overlap:]
            # Try to break at word boundary
            space_idx = tail.find(" ")
            if space_idx != -1 and space_idx < len(tail) - 1:
                tail = tail[space_idx + 1:]
            current_text_parts = [tail]
            current_len = len(tail)
        else:
            current_text_parts = []
            current_len = 0

    for page_num, heading, block in raw_units:
        block_len = len(block)

        # If page number changes, flush current chunk so pages are not mixed together
        if page_num is not None and current_page is not None and page_num != current_page and current_text_parts:
            flush_chunk()
            current_text_parts = []
            current_len = 0

        # If adding block exceeds target_size, flush current chunk
        elif current_len > 0 and (current_len + block_len + 2) > target_size:
            flush_chunk()

        if page_num is not None:
            current_page = page_num
        elif current_page is None:
            current_page = page_num

        if heading is not None:
            active_heading = heading

        current_text_parts.append(block)
        current_len += block_len + 2

    # Flush final remaining content
    if current_text_parts:
        flush_chunk()

    # Filter out tiny leftover chunks if min_chunk_size is set and we have multiple chunks
    if len(chunks) > 1 and min_chunk_size > 0:
        filtered = [c for c in chunks if c.char_count >= min_chunk_size]
        if filtered:
            # Re-index
            for i, c in enumerate(filtered):
                c.chunk_index = i
            return filtered

    return chunks
