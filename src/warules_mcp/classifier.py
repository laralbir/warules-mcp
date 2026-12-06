"""Document classification and corpus version detection for World Archery files."""

import re
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel

from warules_mcp.crawler import DiscoveredDocument
from warules_mcp.models import DocumentCategory, DocumentStatus, ParseStatus

_RULEBOOK_VER_PATH_RE = re.compile(
    r"(?:^|/)Rule_Book_versions/(\d{4}[-_]\d{2}[-_]\d{2})(?:/|$)",
    re.IGNORECASE,
)
_BOOK_RE = re.compile(r"Book[ _-]*(\d+(?:\.\d+)?)", re.IGNORECASE)
_ISO_OR_UNDERSCORE_DATE_RE = re.compile(r"(?<!\d)(\d{4})[-_](\d{2})[-_](\d{2})(?!\d)")
_PERIOD_RE = re.compile(r"(?<!\d)(\d{4}-\d{4})(?!\d)")

_NAMED_MONTH_PATTERNS: tuple[tuple[re.Pattern[str], tuple[int, int, int]], ...] = (
    # (pattern, (year_idx, month_idx, day_idx)) in match.groups()
    (re.compile(r"(?<!\d)(\d{4})\s*[-_/]\s*(\d{1,2})\s+([A-Za-zÀ-ÿ]+)\b"), (0, 2, 1)),
    (re.compile(r"(?<!\d)(\d{4})\s+([A-Za-zÀ-ÿ]+)\s+(\d{1,2})(?!\d)"), (0, 1, 2)),
    (re.compile(r"(?<!\d)(\d{1,2})\s+([A-Za-zÀ-ÿ]+)\s+(\d{4})(?!\d)"), (2, 1, 0)),
    (re.compile(r"\b([A-Za-zÀ-ÿ]+)\s+(\d{1,2}),?\s+(\d{4})(?!\d)"), (2, 0, 1)),
)

_MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "janvier": 1,
    "feb": 2,
    "february": 2,
    "fevrier": 2,
    "février": 2,
    "mar": 3,
    "march": 3,
    "mars": 3,
    "apr": 4,
    "april": 4,
    "avril": 4,
    "may": 5,
    "mai": 5,
    "jun": 6,
    "june": 6,
    "juin": 6,
    "jul": 7,
    "july": 7,
    "juillet": 7,
    "aug": 8,
    "august": 8,
    "aout": 8,
    "août": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "septembre": 9,
    "oct": 10,
    "october": 10,
    "octobre": 10,
    "nov": 11,
    "november": 11,
    "novembre": 11,
    "dec": 12,
    "december": 12,
    "decembre": 12,
    "décembre": 12,
}


class ClassifiedDocument(BaseModel):
    """A discovered document enriched with taxonomy, version, and parseability."""

    discovered: DiscoveredDocument
    language: str
    category: DocumentCategory
    status: DocumentStatus
    book: str | None = None
    version_date: str | None = None
    period: str | None = None
    parse_status: ParseStatus = "parsed"


def _valid_iso_date(year: int, month: int, day: int) -> str | None:
    """Return formatted YYYY-MM-DD if valid calendar date, else None."""
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _extract_date_from_text(text: str) -> str | None:
    """Extract and normalize a calendar date from filenames or titles."""
    if not text:
        return None

    iso_match = _ISO_OR_UNDERSCORE_DATE_RE.search(text)
    if iso_match:
        y, m, d = (int(part) for part in iso_match.groups())
        if parsed := _valid_iso_date(y, m, d):
            return parsed

    for pattern, (y_idx, m_idx, d_idx) in _NAMED_MONTH_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        groups = match.groups()
        month_num = _MONTH_MAP.get(groups[m_idx].lower())
        if month_num is None:
            continue
        if parsed := _valid_iso_date(int(groups[y_idx]), month_num, int(groups[d_idx])):
            return parsed

    return None


def _extract_period(source_path: str) -> str | None:
    """Extract the first YYYY-YYYY period segment from source_path."""
    match = _PERIOD_RE.search(source_path)
    return match.group(1) if match else None


def _resolve_language(doc: DiscoveredDocument) -> str:
    """Determine ISO 639-1 language code from source_path or discovered metadata."""
    segments = [seg.strip().lower() for seg in doc.source_path.split("/") if seg.strip()]
    if "fr" in segments or "french" in segments:
        return "fr"
    if "en" in segments or "english" in segments:
        return "en"
    return doc.language or "en"


def detect_latest_rulebook_version(docs: Sequence[DiscoveredDocument]) -> str | None:
    """Return the maximum valid YYYY-MM-DD date among Rule_Book_versions/<date> paths."""
    versions: list[str] = []
    for doc in docs:
        match = _RULEBOOK_VER_PATH_RE.search(doc.source_path)
        if not match:
            continue
        raw_date = match.group(1).replace("_", "-")
        try:
            versions.append(date.fromisoformat(raw_date).isoformat())
        except ValueError:
            continue
    return max(versions) if versions else None


def detect_latest_bylaw_period(docs: Sequence[DiscoveredDocument]) -> str | None:
    """Return the maximum YYYY-YYYY period among discovered bylaw paths."""
    periods: list[str] = []
    for doc in docs:
        if "bylaws" not in doc.source_path.lower():
            continue
        period = _extract_period(doc.source_path)
        if period is not None:
            periods.append(period)
    return max(periods) if periods else None


def classify_document(
    doc: DiscoveredDocument,
    latest_rulebook_version: str | None,
    latest_bylaw_period: str | None = None,
) -> ClassifiedDocument:
    """Classify a single DiscoveredDocument into domain category, status, and metadata."""
    language = _resolve_language(doc)

    if doc.file_ext.lower() != "pdf":
        return ClassifiedDocument(
            discovered=doc,
            language=language,
            category="form",
            status="reference",
            parse_status="unsupported_format",
        )

    path_lower = doc.source_path.lower()
    title_lower = doc.title.lower()
    url_filename = Path(urlparse(doc.source_url).path).name
    url_lower = doc.source_url.lower()

    ver_match = _RULEBOOK_VER_PATH_RE.search(doc.source_path)
    if ver_match or "rule_book_versions" in path_lower:
        version_date: str | None = None
        if ver_match:
            try:
                version_date = date.fromisoformat(ver_match.group(1).replace("_", "-")).isoformat()
            except ValueError:
                version_date = None
        if version_date is None:
            version_date = _extract_date_from_text(doc.title) or _extract_date_from_text(
                url_filename
            )

        book_match = _BOOK_RE.search(doc.title) or _BOOK_RE.search(url_filename)
        book = book_match.group(1) if book_match else None

        if "difference" in title_lower or "difference" in url_lower:
            return ClassifiedDocument(
                discovered=doc,
                language=language,
                category="rulebook_diff",
                status="reference",
                book=book,
                version_date=version_date,
            )

        status: DocumentStatus = (
            "active"
            if version_date is not None and version_date == latest_rulebook_version
            else "historical"
        )
        return ClassifiedDocument(
            discovered=doc,
            language=language,
            category="rulebook",
            status=status,
            book=book,
            version_date=version_date,
        )

    if "interpretations" in path_lower:
        is_inactive = (
            "inactive" in title_lower
            or "no longer in effect" in title_lower
            or "inactive" in url_lower
            or "inactive" in path_lower
        )
        interp_status: DocumentStatus = "inactive" if is_inactive else "active"
        version_date = _extract_date_from_text(doc.title) or _extract_date_from_text(url_filename)
        return ClassifiedDocument(
            discovered=doc,
            language=language,
            category="interpretation",
            status=interp_status,
            version_date=version_date,
            period=_extract_period(doc.source_path),
        )

    if "bylaws" in path_lower:
        period = _extract_period(doc.source_path)
        bylaw_status: DocumentStatus = (
            "historical"
            if (
                latest_bylaw_period is not None
                and period is not None
                and period < latest_bylaw_period
            )
            else "active"
        )
        return ClassifiedDocument(
            discovered=doc,
            language=language,
            category="bylaw",
            status=bylaw_status,
            version_date=_extract_date_from_text(doc.title),
            period=period,
        )

    if "policies" in path_lower:
        return ClassifiedDocument(
            discovered=doc,
            language=language,
            category="policy",
            status="active",
            version_date=_extract_date_from_text(doc.title),
        )

    if "appeals" in path_lower:
        return ClassifiedDocument(
            discovered=doc,
            language=language,
            category="appeal",
            status="active",
            version_date=_extract_date_from_text(doc.title),
        )

    return ClassifiedDocument(
        discovered=doc,
        language=language,
        category="form",
        status="reference",
        version_date=_extract_date_from_text(doc.title),
    )


def classify_discovered_documents(
    docs: Sequence[DiscoveredDocument],
) -> tuple[str | None, list[ClassifiedDocument]]:
    """Compute corpus_version and classify all discovered documents."""
    corpus_version = detect_latest_rulebook_version(docs)
    latest_bylaw_period = detect_latest_bylaw_period(docs)
    classified = [
        classify_document(doc, corpus_version, latest_bylaw_period) for doc in docs
    ]
    return corpus_version, classified
