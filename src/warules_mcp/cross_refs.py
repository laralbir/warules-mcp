"""Cross-reference extraction and normalization for World Archery documents."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

from warules_mcp.models import DocumentCategory, normalize_article_ref

RelationType = Literal["interprets", "amends_or_cites"]

_REF_PATTERN = re.compile(
    r"(?:"
    r"\b(?:Book|Libro)\s*(?P<book>5\.1|[1-7])"
    r"(?:\s*[,;:\-]?\s*(?:Chapter|Cap[ií]tulo|Cap\.?|Appendix|Ap[eé]ndice|App\.?)\s+\d+)?"
    r"(?:\s*[,;:\-]?\s*(?:(?P<book_prefix>Art(?:icle|[ií]culo|\.|[º°])?|Rule|Regla)\s*)?"
    r"(?P<book_art>\d+(?:\.\d+){1,4}))?"
    r")"
    r"|"
    r"(?:"
    r"(?:(?P<prefix>Art(?:icle|[ií]culo|\.|[º°])?|Rule|Regla)\s*)?"
    r"(?<![\d.])(?P<art>\d+(?:\.\d+){1,4})(?!\.\d|\d)"
    r")",
    re.IGNORECASE,
)

_PRECEDING_NOISE_RE = re.compile(
    r"\b(?:version|ver\.?|v\.?|schema|release|rev\.?|page|p\.?|pp\.?|fig\.?|table"
    r"|edici[oó]n|versi[oó]n|fecha|p[aá]g\.?)\s*$",
    re.IGNORECASE,
)

_FOLLOWING_UNIT_RE = re.compile(
    r"^\s*(?:mm|cm|dm|km|m|kg|lbs?|oz|inch(?:es)?|ft|yds?|sec|min|hz|mph|fps|%)\b|^\s*%",
    re.IGNORECASE,
)


class CrossRef(BaseModel):
    """Structured cross-reference extracted from document text."""

    target_book: str | None = None
    target_article_ref: str
    relation_type: RelationType


def _is_false_positive(
    text: str,
    art_start: int,
    art_end: int,
    raw_art: str,
    has_explicit_prefix: bool,
) -> bool:
    """Return True if a numeric dotted match looks like a date, version, or measurement."""
    if not has_explicit_prefix:
        if art_start > 0 and (text[art_start - 1].isalnum() or text[art_start - 1] in "._"):
            return True
        if art_end < len(text) and text[art_end].isalnum():
            return True

    parts = raw_art.split(".")
    if any(len(part) >= 4 for part in parts):
        return True
    if any(len(part) >= 2 and part.startswith("0") for part in parts):
        return True

    if not has_explicit_prefix:
        if parts[0] == "0":
            return True
        if len(parts) == 2:
            before = text[max(0, art_start - 24) : art_start]
            if _PRECEDING_NOISE_RE.search(before):
                return True
            after = text[art_end : min(len(text), art_end + 24)]
            if _FOLLOWING_UNIT_RE.search(after):
                return True

    return False


def extract_cross_references(
    text: str,
    source_category: DocumentCategory,
) -> list[CrossRef]:
    """Extract deduplicated, normalized cross-references in deterministic order."""
    if not text:
        return []

    relation_type: RelationType = (
        "interprets" if source_category == "interpretation" else "amends_or_cites"
    )
    results: list[CrossRef] = []
    seen: set[tuple[str | None, str, RelationType]] = set()

    for match in _REF_PATTERN.finditer(text):
        book = match.group("book")
        if book is not None:
            raw_art = match.group("book_art")
            if raw_art is None:
                continue
            art_start = match.start("book_art")
            art_end = match.end("book_art")
            has_prefix = True
        else:
            raw_art = match.group("art")
            if raw_art is None:
                continue
            art_start = match.start("art")
            art_end = match.end("art")
            has_prefix = match.group("prefix") is not None

        if _is_false_positive(text, art_start, art_end, raw_art, has_prefix):
            continue

        normalized = normalize_article_ref(raw_art)
        if normalized is None:
            continue

        key = (book, normalized, relation_type)
        if key in seen:
            continue
        seen.add(key)
        results.append(
            CrossRef(
                target_book=book,
                target_article_ref=normalized,
                relation_type=relation_type,
            )
        )

    return results


def extract_referenced_article_strings(text: str) -> list[str]:
    """Return deduplicated referenced article strings compatible with parse_book_and_article."""
    refs = extract_cross_references(text, source_category="interpretation")
    formatted = [
        f"Book {ref.target_book}, {ref.target_article_ref}"
        if ref.target_book
        else ref.target_article_ref
        for ref in refs
    ]
    return list(dict.fromkeys(formatted))
