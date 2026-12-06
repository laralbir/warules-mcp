"""Evaluation suite of realistic athlete and judge queries across books & languages (T13)."""

from __future__ import annotations

from pathlib import Path

import pytest

from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.search import RulesSearchEngine
from warules_mcp.storage import save_manifest, save_parsed_document


def _seed_realistic_eval_corpus(data_dir: Path) -> None:
    parsed_dir = data_dir / "parsed"

    book3_2026 = ParsedDocument(
        doc_id="book3-target-2026",
        title="EN-Book_3_-_2026-08-15_Version",
        language="en",
        category="rulebook",
        status="active",
        book="3",
        version_date="2026-08-15",
        uploaded_at="2026-08-15 10:00",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=6003",
        file_ext="pdf",
        page_count=55,
        sections=[
            ParsedSection(
                section_id="book3-target-2026#11.1.2",
                doc_id="book3-target-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 11",
                article_ref="11.1.2",
                title="Barebow Division Equipment and Weights",
                body=(
                    "In the barebow division, the unbraced bow complete with permitted "
                    "accessories and weights must pass through a ring with an inside diameter "
                    "of 12.2cm. Weights may be attached only to the lower part of the riser."
                ),
                page_start=14,
                page_end=15,
                referenced_articles=[],
                order_index=0,
            ),
            ParsedSection(
                section_id="book3-target-2026#12.2.1",
                doc_id="book3-target-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 12",
                article_ref="12.2.1",
                title="Equipment Failure and Bowstring Repair Time",
                body=(
                    "In the event of an equipment failure such as a broken bowstring, "
                    "the athlete shall be given up to 15 minutes repair time to fix the "
                    "equipment and make up any unshot arrows."
                ),
                page_start=19,
                page_end=20,
                referenced_articles=[],
                order_index=1,
            ),
            ParsedSection(
                section_id="book3-target-2026#14.2.5",
                doc_id="book3-target-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 14",
                article_ref="14.2.5",
                title="Bouncer and Pass-Through Arrows",
                body=(
                    "An arrow that hits the target face and rebounds (bouncer) or passes "
                    "through the target butt (pass-through) shall be scored according to the "
                    "unmarked hole in the target face if confirmed by a judge."
                ),
                page_start=27,
                page_end=27,
                referenced_articles=[],
                order_index=2,
            ),
        ],
    )

    book4_2026 = ParsedDocument(
        doc_id="book4-field-2026",
        title="EN-Book_4_-_2026-08-15_Version",
        language="en",
        category="rulebook",
        status="active",
        book="4",
        version_date="2026-08-15",
        uploaded_at="2026-08-15 10:01",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=6004",
        file_ext="pdf",
        page_count=48,
        sections=[
            ParsedSection(
                section_id="book4-field-2026#22.1.1",
                doc_id="book4-field-2026",
                language="en",
                category="rulebook",
                status="active",
                book="4",
                chapter="Chapter 22",
                article_ref="22.1.1",
                title="Field Barebow Division and Target Distances",
                body=(
                    "For Field Archery barebow division, athletes shoot unmarked and marked "
                    "target distances from blue pegs up to 50 metres without sights."
                ),
                page_start=10,
                page_end=11,
                referenced_articles=[],
                order_index=0,
            ),
        ],
    )

    book5_1_2026 = ParsedDocument(
        doc_id="book5-1-para-2026",
        title="EN-Book_5.1_Para_Archery_Classification_Rules_2026-08-15_Version",
        language="en",
        category="rulebook",
        status="active",
        book="5.1",
        version_date="2026-08-15",
        uploaded_at="2026-08-15 10:02",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=6005",
        file_ext="pdf",
        page_count=32,
        sections=[
            ParsedSection(
                section_id="book5-1-para-2026#3.2",
                doc_id="book5-1-para-2026",
                language="en",
                category="rulebook",
                status="active",
                book="5.1",
                chapter="Chapter 3",
                article_ref="3.2",
                title="Para Archery Wheelchair and Stool Classification",
                body=(
                    "Athletes eligible for W1 or Open Para Archery classification may use a "
                    "wheelchair or shooting stool with approved assistive supports."
                ),
                page_start=6,
                page_end=7,
                referenced_articles=[],
                order_index=0,
            ),
        ],
    )

    book3_hist_2024 = ParsedDocument(
        doc_id="book3-target-2024",
        title="EN-Book_3_-_2024-01-15_Version",
        language="en",
        category="rulebook",
        status="historical",
        book="3",
        version_date="2024-01-15",
        uploaded_at="2024-01-15 09:00",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2024-01-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=5003",
        file_ext="pdf",
        page_count=52,
        sections=[
            ParsedSection(
                section_id="book3-target-2024#11.1.2",
                doc_id="book3-target-2024",
                language="en",
                category="rulebook",
                status="historical",
                book="3",
                chapter="Chapter 11",
                article_ref="11.1.2",
                title="Barebow Division Equipment (Historical 2024)",
                body="Historical 2024 barebow weights and 12.2cm ring wording.",
                page_start=14,
                page_end=14,
                referenced_articles=[],
                order_index=0,
            ),
            ParsedSection(
                section_id="book3-target-2024#14.2.5",
                doc_id="book3-target-2024",
                language="en",
                category="rulebook",
                status="historical",
                book="3",
                chapter="Chapter 14",
                article_ref="14.2.5",
                title="Bouncer Arrows (Historical 2024)",
                body="Historical 2024 bouncer and pass-through scoring text.",
                page_start=26,
                page_end=26,
                referenced_articles=[],
                order_index=1,
            ),
        ],
    )

    book3_diff_2026 = ParsedDocument(
        doc_id="book3-diff-2026",
        title="EN-Book_3_-_Differences_-_2026-08-15_Version",
        language="en",
        category="rulebook_diff",
        status="reference",
        book="3",
        version_date="2026-08-15",
        uploaded_at="2026-08-15 10:05",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=6013",
        file_ext="pdf",
        page_count=5,
        sections=[
            ParsedSection(
                section_id="book3-diff-2026#11.1.2",
                doc_id="book3-diff-2026",
                language="en",
                category="rulebook_diff",
                status="reference",
                book="3",
                chapter="Chapter 11",
                article_ref="11.1.2",
                title="2026 Rulebook Changes: Barebow Weights & Equipment Failure",
                body=(
                    "2026 update to Book 3 Art. 11.1.2 barebow riser weights and Art. 12.2.1 "
                    "equipment failure repair procedures."
                ),
                page_start=1,
                page_end=2,
                referenced_articles=["Book 3, 11.1.2", "Book 3, 12.2.1"],
                order_index=0,
            ),
        ],
    )

    interp_barebow = ParsedDocument(
        doc_id="interp-barebow-weights",
        title="Barebow Weight Configuration",
        language="en",
        category="interpretation",
        status="active",
        book=None,
        version_date="2025-05-10",
        uploaded_at="2025-05-10 09:00",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7101",
        file_ext="pdf",
        page_count=2,
        sections=[
            ParsedSection(
                section_id="interp-barebow-weights#s0",
                doc_id="interp-barebow-weights",
                language="en",
                category="interpretation",
                status="active",
                book=None,
                chapter=None,
                article_ref=None,
                title="Barebow Weight Configuration",
                body=(
                    "Official interpretation of Book 3, Art. 11.1.2: barebow weights "
                    "attached to the lower riser must pass through the 12.2cm ring."
                ),
                page_start=1,
                page_end=2,
                referenced_articles=["Book 3, 11.1.2"],
                order_index=0,
            ),
        ],
    )

    interp_kinesio = ParsedDocument(
        doc_id="interp-kinesio-tape",
        title="Kinesio tape",
        language="en",
        category="interpretation",
        status="active",
        book=None,
        version_date="2024-09-01",
        uploaded_at="2024-09-01 09:00",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7102",
        file_ext="pdf",
        page_count=1,
        sections=[
            ParsedSection(
                section_id="interp-kinesio-tape#s0",
                doc_id="interp-kinesio-tape",
                language="en",
                category="interpretation",
                status="active",
                book=None,
                chapter=None,
                article_ref=None,
                title="Kinesio tape on bow hand and fingers",
                body=(
                    "Kinesio tape is permitted on the wrist or forearm, provided it does not "
                    "act as additional finger protection or a shooting aid under Book 3, 11.1.2."
                ),
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, 11.1.2"],
                order_index=0,
            ),
        ],
    )

    interp_para_stool = ParsedDocument(
        doc_id="interp-para-cushion-stool",
        title="Para Archery Cushion Stool",
        language="en",
        category="interpretation",
        status="active",
        book=None,
        version_date="2025-03-20",
        uploaded_at="2025-03-20 09:00",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7103",
        file_ext="pdf",
        page_count=2,
        sections=[
            ParsedSection(
                section_id="interp-para-cushion-stool#s0",
                doc_id="interp-para-cushion-stool",
                language="en",
                category="interpretation",
                status="active",
                book=None,
                chapter=None,
                article_ref=None,
                title="Para Archery Cushion Stool",
                body=(
                    "In reference to Book 5.1, Art. 3.2, a cushion on a shooting stool "
                    "for Para Archery classification must comply with seating rules."
                ),
                page_start=1,
                page_end=2,
                referenced_articles=["Book 5.1, 3.2"],
                order_index=0,
            ),
        ],
    )

    interp_inactive = ParsedDocument(
        doc_id="interp-inactive-2022",
        title="Inactive Interpretations 2022-08-15",
        language="en",
        category="interpretation",
        status="inactive",
        book=None,
        version_date="2022-08-15",
        uploaded_at="2022-08-15 08:00",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7199",
        file_ext="pdf",
        page_count=8,
        sections=[
            ParsedSection(
                section_id="interp-inactive-2022#s0",
                doc_id="interp-inactive-2022",
                language="en",
                category="interpretation",
                status="inactive",
                book=None,
                chapter=None,
                article_ref=None,
                title="Inactive Interpretations 2022-08-15",
                body=(
                    "Superseded rulings on barebow weights, bouncer arrows, bowstring "
                    "equipment failure, kinesio tape, and para archery stool."
                ),
                page_start=1,
                page_end=8,
                referenced_articles=["Book 3, 11.1.2", "Book 5.1, 3.2"],
                order_index=0,
            ),
        ],
    )

    appeal_jury = ParsedDocument(
        doc_id="appeal-jury-part2",
        title="Appeal Procedure: Part 2 - Jury Members",
        language="en",
        category="appeal",
        status="active",
        book=None,
        version_date="2025-01-10",
        uploaded_at="2025-01-10 12:00",
        source_dir_id="761",
        source_path="Rules/Appeals",
        source_url="https://extranet.worldarchery.sport/documents/?id=8002",
        file_ext="pdf",
        page_count=3,
        sections=[
            ParsedSection(
                section_id="appeal-jury-part2#s0",
                doc_id="appeal-jury-part2",
                language="en",
                category="appeal",
                status="active",
                book=None,
                chapter=None,
                article_ref=None,
                title="Appeal Procedure: Part 2 - Jury Members",
                body=(
                    "A Jury of Appeal composed of three jury members reviews written "
                    "appeals submitted within the official protest deadline."
                ),
                page_start=1,
                page_end=3,
                referenced_articles=[],
                order_index=0,
            ),
        ],
    )

    docs = [
        book3_2026,
        book4_2026,
        book5_1_2026,
        book3_hist_2024,
        book3_diff_2026,
        interp_barebow,
        interp_kinesio,
        interp_para_stool,
        interp_inactive,
        appeal_jury,
    ]
    entries: list[ManifestEntry] = []
    for doc in docs:
        relpath = save_parsed_document(doc, parsed_dir)
        entries.append(
            ManifestEntry(
                doc_id=doc.doc_id,
                title=doc.title,
                language=doc.language,
                category=doc.category,
                status=doc.status,
                book=doc.book,
                version_date=doc.version_date,
                uploaded_at=doc.uploaded_at,
                source_url=doc.source_url,
                file_ext=doc.file_ext,
                parsed_path=relpath,
                parse_status=doc.parse_status,
                section_count=len(doc.sections),
            )
        )

    manifest = Manifest(
        corpus_version="2026-08-15",
        latest_rulebook_version="2026-08-15",
        default_language="en",
        available_languages=["en"],
        detected_languages_upstream=["en", "fr"],
        last_synced_at="2026-12-06T12:00:00Z",
        documents=entries,
    )
    save_manifest(manifest, data_dir / "manifest.json")


@pytest.fixture
def eval_engine(tmp_data_dirs: dict[str, Path]) -> RulesSearchEngine:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_realistic_eval_corpus(data_dir)
    return RulesSearchEngine(data_dir)


@pytest.mark.parametrize(
    ("query", "book", "expected_section_id"),
    [
        # 1. Spanish: barebow weights / 12.2cm ring
        ("arco desnudo pesos 12.2cm", None, "book3-target-2026#11.1.2"),
        # 2. English: barebow weights configuration
        ("barebow weights configuration", None, "book3-target-2026#11.1.2"),
        # 3. Spanish: bounced arrow
        ("flecha rebotada en la diana", None, "book3-target-2026#14.2.5"),
        # 4. Spanish: pass-through arrow
        ("flecha que traspasa la diana", None, "book3-target-2026#14.2.5"),
        # 5. English: bouncer and pass-through arrow
        ("bouncer pass-through arrow scoring", None, "book3-target-2026#14.2.5"),
        # 6. Spanish: broken bowstring / equipment failure repair time
        ("rotura de cuerda fallo de equipo tiempo reparacion", None, "book3-target-2026#12.2.1"),
        # 7. English: equipment failure bowstring repair time
        ("equipment failure bowstring repair time", None, "book3-target-2026#12.2.1"),
        # 8. English: Field barebow target distances in Book 4
        ("field barebow target distances", "4", "book4-field-2026#22.1.1"),
        # 9. English: Para archery classification stool/wheelchair Book 5.1
        ("para archery stool wheelchair classification Book 5.1", None, "book5-1-para-2026#3.2"),
        # 10. Spanish/English: Kinesio tape interpretation
        ("cinta kinesiologica kinesio tape", None, "interp-kinesio-tape#s0"),
        # 11. Spanish: Appeal procedure jury
        ("procedimiento apelacion jurado", None, "appeal-jury-part2#s0"),
        # 12. English: Appeal procedure jury members
        ("appeal procedure jury members", None, "appeal-jury-part2#s0"),
    ],
)
def test_eval_queries_top3_precision_and_zero_leaks(
    eval_engine: RulesSearchEngine,
    query: str,
    book: str | None,
    expected_section_id: str,
) -> None:
    response = eval_engine.search_rules(query=query, book=book, limit=8)
    assert "error_code" not in response
    results = response["results"]
    assert results, f"Expected results for query={query!r}"

    top3_ids = [item["section_id"] for item in results[:3]]
    assert expected_section_id in top3_ids, (
        f"Query {query!r} missed {expected_section_id!r} in top-3: {top3_ids}"
    )

    # Zero leakage of historical, inactive, or rulebook_diff documents in default active search.
    for item in results:
        assert item["status"] == "active"
        assert item["category"] not in {"rulebook_diff", "form"}
        assert item["doc_id"] not in {
            "book3-target-2024",
            "book3-diff-2026",
            "interp-inactive-2022",
        }


def test_eval_automatic_interpretation_linking_and_recent_changes(
    eval_engine: RulesSearchEngine,
) -> None:
    # Book 3 Art. 11.1.2 must link active interpretations (Barebow Weight Configuration,
    # Kinesio tape) and never include Inactive Interpretations 2022-08-15.
    art_11 = eval_engine.get_article("11.1.2", book="3")
    assert art_11["article"]["section_id"] == "book3-target-2026#11.1.2"
    linked_11_ids = {item["doc_id"] for item in art_11["linked_interpretations"]}
    assert "interp-barebow-weights" in linked_11_ids
    assert "interp-kinesio-tape" in linked_11_ids
    assert "interp-inactive-2022" not in linked_11_ids

    # Book 5.1 Art. 3.2 must link Para Archery Cushion Stool.
    art_3_2 = eval_engine.get_article("Book 5.1, Art. 3.2")
    assert art_3_2["article"]["section_id"] == "book5-1-para-2026#3.2"
    linked_3_2_ids = {item["doc_id"] for item in art_3_2["linked_interpretations"]}
    assert linked_3_2_ids == {"interp-para-cushion-stool"}

    # Recent changes for 2026 must return only rulebook_diff documents.
    changes = eval_engine.get_recent_changes(book="3", query="2026 barebow")
    assert changes["total"] == 1
    assert changes["results"][0]["doc_id"] == "book3-diff-2026"
    assert changes["results"][0]["category"] == "rulebook_diff"
