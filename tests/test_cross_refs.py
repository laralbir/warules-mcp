"""Tests for cross-reference extraction from World Archery documents."""

from warules_mcp.cross_refs import (
    CrossRef,
    extract_cross_references,
    extract_referenced_article_strings,
)
from warules_mcp.models import parse_book_and_article


def test_extract_multiple_cross_references_formats() -> None:
    text = (
        "See Book 3, Art. 11.4.2.1 and Book 5.1, 3.2; also Article 22.1, "
        "Art. 7.2.1. and Rule 11.1.2 for full details."
    )
    refs = extract_cross_references(text, source_category="interpretation")
    assert refs == [
        CrossRef(
            target_book="3",
            target_article_ref="11.4.2.1",
            relation_type="interprets",
        ),
        CrossRef(
            target_book="5.1",
            target_article_ref="3.2",
            relation_type="interprets",
        ),
        CrossRef(
            target_book=None,
            target_article_ref="22.1",
            relation_type="interprets",
        ),
        CrossRef(
            target_book=None,
            target_article_ref="7.2.1",
            relation_type="interprets",
        ),
        CrossRef(
            target_book=None,
            target_article_ref="11.1.2",
            relation_type="interprets",
        ),
    ]


def test_relation_type_depends_on_source_category() -> None:
    text = "Amends Book 2, Article 7.1.1 and cites Art. 8.2."
    for category in ("bylaw", "policy", "appeal", "rulebook", "rulebook_diff"):
        refs = extract_cross_references(text, source_category=category)
        assert len(refs) == 2
        assert all(ref.relation_type == "amends_or_cites" for ref in refs)


def test_avoids_false_positives_dates_versions_and_page_numbers() -> None:
    text = (
        "Effective date 2026-08-15 and 15.08.2026 (also 2026.08.15 or 1.8.2026). "
        "Document version 1.0, v2.1, Page 12, page 3, Book 5.1 overview. "
        "Actual ref: Book 3, Art. 11.1.2 and 12.5 cm measurement."
    )
    refs = extract_cross_references(text, source_category="interpretation")
    assert refs == [
        CrossRef(
            target_book="3",
            target_article_ref="11.1.2",
            relation_type="interprets",
        )
    ]


def test_deduplicates_preserving_deterministic_order() -> None:
    text = (
        "First check Art. 22.1, then Book 3, Art. 11.4.2.1, "
        "again Article 22.1. and Book 3, 11.4.2.1."
    )
    refs = extract_cross_references(text, source_category="bylaw")
    assert refs == [
        CrossRef(
            target_book=None,
            target_article_ref="22.1",
            relation_type="amends_or_cites",
        ),
        CrossRef(
            target_book="3",
            target_article_ref="11.4.2.1",
            relation_type="amends_or_cites",
        ),
    ]


def test_extract_referenced_article_strings_compatible_with_models() -> None:
    text = "See Book 3, Art. 11.4.2.1 and Book 5.1, 3.2; also Article 22.1 and Art. 22.1."
    strings = extract_referenced_article_strings(text)
    assert strings == ["Book 3, 11.4.2.1", "Book 5.1, 3.2", "22.1"]
    parsed = [parse_book_and_article(item) for item in strings]
    assert parsed == [("3", "11.4.2.1"), ("5.1", "3.2"), (None, "22.1")]


def test_extract_spanish_and_chapter_or_appendix_cross_references() -> None:
    text = (
        "Edición 21.11, versión 2.1, pág. 3.4: "
        "Libro 3, Capítulo 11, Artículo 11.3.3; "
        "Libro3, App. 2, Art. 3.3; "
        "Book 3, Chapter 11, Article 11.3.3; "
        "Artículo 22.3.6.1 y Artº 5.3.1.2."
    )
    refs = extract_cross_references(text, source_category="interpretation")
    assert refs == [
        CrossRef(target_book="3", target_article_ref="11.3.3", relation_type="interprets"),
        CrossRef(target_book="3", target_article_ref="3.3", relation_type="interprets"),
        CrossRef(target_book=None, target_article_ref="22.3.6.1", relation_type="interprets"),
        CrossRef(target_book=None, target_article_ref="5.3.1.2", relation_type="interprets"),
    ]
