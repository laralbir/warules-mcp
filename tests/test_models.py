"""Tests for domain models and article reference normalization."""

import pytest
from pydantic import ValidationError

from warules_mcp.models import (
    Manifest,
    ManifestEntry,
    ParsedDocument,
    ParsedSection,
    normalize_article_ref,
    parse_book_and_article,
)


def test_book_is_always_string_including_book_5_1() -> None:
    section_51 = ParsedSection(
        section_id="doc1#3.2",
        doc_id="doc1",
        category="rulebook",
        status="active",
        book="5.1",
        article_ref="3.2",
        title="Para Archery Classification",
        body="Classification details.",
        page_start=1,
        page_end=1,
        order_index=0,
    )
    doc_51 = ParsedDocument(
        doc_id="doc1",
        title="Book 5.1",
        category="rulebook",
        status="active",
        book="5.1",
        source_dir_id="1419",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://documents.worldarchery.sport/example.pdf",
        file_ext="pdf",
        sections=[section_51],
    )
    assert isinstance(section_51.book, str)
    assert section_51.book == "5.1"
    assert isinstance(doc_51.book, str)

    with pytest.raises(ValidationError):
        ParsedDocument(
            doc_id="doc-bad",
            title="Invalid int book",
            category="rulebook",
            status="active",
            book=5,  # type: ignore[arg-type]
            source_dir_id="1419",
            source_path="Rules/Rule_Book_versions/2026-08-15/EN",
            source_url="https://documents.worldarchery.sport/bad.pdf",
            file_ext="pdf",
        )


def test_optional_fields_default_to_none() -> None:
    section = ParsedSection(
        section_id="doc1#0000",
        doc_id="doc1",
        category="rulebook",
        status="active",
        title="Front Matter",
        body="Table of contents",
        page_start=1,
        page_end=2,
        order_index=0,
    )
    assert section.article_ref is None
    assert section.book is None
    assert section.chapter is None
    assert section.referenced_articles == []

    doc = ParsedDocument(
        doc_id="doc1",
        title="Appeals Procedure",
        category="appeal",
        status="active",
        source_dir_id="77",
        source_path="Rules/Appeals",
        source_url="https://documents.worldarchery.sport/appeals.pdf",
        file_ext="pdf",
    )
    assert doc.version_date is None
    assert doc.uploaded_at is None
    assert doc.sha256 is None
    assert doc.period is None
    assert doc.parse_error is None
    assert doc.language == "en"
    assert doc.parse_status == "parsed"

    manifest = Manifest()
    assert manifest.source_root_url == "https://extranet.worldarchery.sport/documents/?dir=47"
    assert manifest.corpus_version is None
    assert manifest.latest_rulebook_version is None
    assert manifest.last_synced_at is None
    assert manifest.default_language == "en"
    assert manifest.available_languages == ["en"]


def test_manifest_uses_manifest_entry() -> None:
    entry = ManifestEntry(
        doc_id="extranet-6021",
        title="Inactive Interpretations 2022-08-15",
        language="en",
        category="interpretation",
        status="inactive",
        version_date="2022-08-15",
        uploaded_at="2022-08-17 15:40",
        source_url="https://documents.worldarchery.sport/Inactive.pdf",
        file_ext="pdf",
        parsed_path="en/interpretation/extranet-6021.json",
        parse_status="parsed",
        section_count=4,
    )
    manifest = Manifest(
        corpus_version="2026-08-15",
        latest_rulebook_version="2026-08-15",
        documents=[entry],
    )
    assert len(manifest.documents) == 1
    assert isinstance(manifest.documents[0], ManifestEntry)
    assert manifest.corpus_version == "2026-08-15"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Art. 11.4.2.1.", "11.4.2.1"),
        ("Article 22.1.1", "22.1.1"),
        (" 7.2.1.3 ", "7.2.1.3"),
        ("11.1.2", "11.1.2"),
        ("Appendix 1.", "Appendix 1"),
        ("Apéndice 2", "Appendix 2"),
        ("App. 2.", "Appendix 2"),
        ("Rule 4.5.2", "4.5.2"),
        ("Artículo 11.3.3", "11.3.3"),
        ("Artº 5.3.1.2", "5.3.1.2"),
        ("Regla 3.2", "3.2"),
        ("", None),
        ("   ", None),
    ],
)
def test_normalize_article_ref(raw: str, expected: str | None) -> None:
    assert normalize_article_ref(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Book 5.1, Art. 3.2", ("5.1", "3.2")),
        ("Libro 5.1, Art. 3.2", ("5.1", "3.2")),
        ("Book 3, 11.1.2", ("3", "11.1.2")),
        ("Libro 3, Artículo 11.3.3", ("3", "11.3.3")),
        ("Book 4 - Article 22.1.1.", ("4", "22.1.1")),
        ("Art. 11.4.2.1.", (None, "11.4.2.1")),
        ("11.1.2", (None, "11.1.2")),
        ("", (None, None)),
    ],
)
def test_parse_book_and_article(raw: str, expected: tuple[str | None, str | None]) -> None:
    assert parse_book_and_article(raw) == expected
