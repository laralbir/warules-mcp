"""Domain models and article reference normalization for World Archery rules."""

import re
from typing import Literal

from pydantic import BaseModel, Field

DocumentCategory = Literal[
    "rulebook",
    "rulebook_diff",
    "interpretation",
    "rfeta_regulation",
    "bylaw",
    "policy",
    "appeal",
    "form",
]

DocumentStatus = Literal["active", "historical", "inactive", "reference"]
ParseStatus = Literal["parsed", "scanned_no_text", "unsupported_format", "error"]

_BOOK_RE = re.compile(r"\b(?:Book|Libro)\s*(?P<book>5\.1|[1-7])\b", re.IGNORECASE)
_APPENDIX_RE = re.compile(
    r"^\s*(?:Appendix|Ap[eé]ndice|App\.?)\s*(\d+)\.?\s*$",
    re.IGNORECASE,
)
_PREFIX_RE = re.compile(
    r"^\s*(?:Art(?:icle|[ií]culo|\.|[º°])?|Rule|Regla)\s*",
    re.IGNORECASE,
)
_NUMERIC_REF_RE = re.compile(r"\b(\d+(?:\.\d+){1,4})\b")


def normalize_article_ref(raw: str | None) -> str | None:
    """Normalize an article or appendix reference string.

    Examples:
        "Art. 11.4.2.1." -> "11.4.2.1"
        "Article 22.1.1" -> "22.1.1"
        "Appendix 1." -> "Appendix 1"
        "Apéndice 2" -> "Appendix 2"
    """
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None

    app_match = _APPENDIX_RE.match(cleaned)
    if app_match:
        num = app_match.group(1)
        return f"Appendix {num}"

    cleaned = _PREFIX_RE.sub("", cleaned).strip().rstrip(".").strip()
    if not cleaned:
        return None
    num_match = _NUMERIC_REF_RE.fullmatch(cleaned)
    if num_match:
        return num_match.group(1)
    return cleaned if any(ch.isdigit() for ch in cleaned) else None


def parse_book_and_article(raw: str | None) -> tuple[str | None, str | None]:
    """Extract (book, article_ref) from strings like 'Book 5.1, Art. 3.2'."""
    if raw is None:
        return (None, None)
    text = raw.strip()
    if not text:
        return (None, None)

    book: str | None = None
    book_match = _BOOK_RE.search(text)
    if book_match:
        book = book_match.group("book")
        remainder = (text[: book_match.start()] + " " + text[book_match.end() :]).strip()
        remainder = remainder.lstrip(",;:- ").strip()
    else:
        remainder = text

    article_ref = normalize_article_ref(remainder) if remainder else None
    return (book, article_ref)


class ParsedSection(BaseModel):
    """A single structured section (article, chapter, or block) of a document."""

    section_id: str
    doc_id: str
    language: str = "en"
    category: DocumentCategory
    status: DocumentStatus
    book: str | None = None
    chapter: str | None = None
    article_ref: str | None = None
    title: str
    body: str
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    referenced_articles: list[str] = Field(default_factory=list)
    order_index: int = Field(ge=0)


class ParsedDocument(BaseModel):
    """Canonical representation of a parsed World Archery document."""

    schema_version: str = "1.0"
    doc_id: str
    title: str
    language: str = "en"
    category: DocumentCategory
    status: DocumentStatus
    book: str | None = None
    version_date: str | None = None
    period: str | None = None
    uploaded_at: str | None = None
    source_dir_id: str
    source_path: str
    source_url: str
    file_ext: str
    sha256: str | None = None
    parse_status: ParseStatus = "parsed"
    parse_error: str | None = None
    page_count: int = 0
    sections: list[ParsedSection] = Field(default_factory=list)


class ManifestEntry(BaseModel):
    """Lightweight inventory entry stored inside data/manifest.json."""

    doc_id: str
    title: str
    language: str
    category: DocumentCategory
    status: DocumentStatus
    book: str | None = None
    version_date: str | None = None
    period: str | None = None
    uploaded_at: str | None = None
    source_url: str
    file_ext: str
    sha256: str | None = None
    parsed_path: str | None = None
    parse_status: ParseStatus
    section_count: int = 0


class Manifest(BaseModel):
    """Master inventory of all tracked World Archery documents under ?dir=47."""

    schema_version: str = "1.0"
    source_root_url: str = "https://extranet.worldarchery.sport/documents/?dir=47"
    corpus_version: str | None = None
    latest_rulebook_version: str | None = None
    default_language: str = "en"
    available_languages: list[str] = Field(default_factory=lambda: ["en"])
    detected_languages_upstream: list[str] = Field(default_factory=lambda: ["en"])
    last_synced_at: str | None = None
    documents: list[ManifestEntry] = Field(default_factory=list)
