"""Article text extraction and cleaning for article-to-podcast pipeline."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

import trafilatura

logger = logging.getLogger(__name__)


@dataclass
class ExtractionResult:
    text: Optional[str]    # cleaned text with title prepended, or None on failure
    title: Optional[str]   # article title if detected
    char_count: int
    success: bool
    error: Optional[str]   # error message if success=False


def Cleaning_Pass(text: str) -> str:
    """Remove extraneous content from extracted article text.

    Removes:
    - Lines beginning with Photo:, Caption:, Credit:, Image: (case-insensitive)
    - Lines containing social share prompts (case-insensitive)
    - Lines containing advertisement labels (case-insensitive)
    - Lines beginning with Published: or Updated: (case-insensitive)
    - Orphan lines: under 30 chars that don't end with . ! ? or :
    - Normalizes multiple blank lines to single blank lines
    """
    lines = text.splitlines()
    cleaned = []

    prefix_patterns = re.compile(
        r"^(photo|caption|credit|image|published|updated)\s*:",
        re.IGNORECASE,
    )
    contains_patterns = re.compile(
        r"(share this article|tweet this|follow us on|advertisement|sponsored content)",
        re.IGNORECASE,
    )

    for line in lines:
        stripped = line.strip()

        # Remove lines matching prefix patterns
        if prefix_patterns.match(stripped):
            continue

        # Remove lines matching contains patterns
        if contains_patterns.search(stripped):
            continue

        # Remove orphan lines: under 30 chars that don't end with sentence punctuation
        if stripped and len(stripped) < 30 and stripped[-1] not in ".!?:":
            continue

        cleaned.append(line)

    # Normalize multiple blank lines to a single blank line
    result_lines = []
    prev_blank = False
    for line in cleaned:
        is_blank = line.strip() == ""
        if is_blank and prev_blank:
            continue
        result_lines.append(line)
        prev_blank = is_blank

    return "\n".join(result_lines)


def extract(url: str) -> ExtractionResult:
    """Fetch and extract article text from a URL.

    Returns ExtractionResult with cleaned text (title prepended) on success,
    or a failure result if extraction fails or text is too short.
    """
    # Step 1: Fetch the page
    downloaded = trafilatura.fetch_url(url)
    if downloaded is None:
        logger.warning("Failed to fetch URL: %s", url)
        return ExtractionResult(
            text=None,
            title=None,
            char_count=0,
            success=False,
            error=f"Failed to fetch URL: {url}",
        )

    # Step 2: Extract body text and title using bare_extraction
    doc = trafilatura.bare_extraction(
        downloaded,
        include_comments=False,
        include_tables=False,
        no_fallback=False,
        with_metadata=True,
    )

    if doc is None or not doc.text:
        logger.warning("trafilatura returned no text for URL: %s", url)
        return ExtractionResult(
            text=None,
            title=None,
            char_count=0,
            success=False,
            error=f"No text extracted from URL: {url}",
        )

    body = doc.text or ""
    title = doc.title or None

    # Step 3: Prepend title if detected
    if title:
        full_text = f"{title}\n\n{body}"
    else:
        full_text = body

    # Step 4: Apply Cleaning_Pass
    cleaned_text = Cleaning_Pass(full_text)

    # Step 5: Check minimum length
    if len(cleaned_text) < 200:
        logger.warning(
            "Extracted text too short (%d chars) for URL: %s",
            len(cleaned_text),
            url,
        )
        return ExtractionResult(
            text=None,
            title=title,
            char_count=len(cleaned_text),
            success=False,
            error=f"Extracted text too short ({len(cleaned_text)} chars, minimum 200)",
        )

    logger.info(
        "Successfully extracted %d chars from URL: %s (title: %s)",
        len(cleaned_text),
        url,
        title,
    )
    return ExtractionResult(
        text=cleaned_text,
        title=title,
        char_count=len(cleaned_text),
        success=True,
        error=None,
    )
