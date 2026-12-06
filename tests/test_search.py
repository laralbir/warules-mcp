"""Tests for RulesSearchEngine: Layer 1/2 retrieval, ES-EN glossary, FTS5 safety, errors (T09)."""

from pathlib import Path

from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.search import RulesSearchEngine
from warules_mcp.storage import save_manifest, save_parsed_document


def _seed_full_corpus(data_dir: Path) -> None:
    parsed_dir = data_dir / "parsed"

    book3_active = ParsedDocument(
        doc_id="book3-2026",
        title="EN-Book_3_-_2026-08-15_Version",
        language="en",
        category="rulebook",
        status="active",
        book="3",
        version_date="2026-08-15",
        uploaded_at="2026-08-15 10:00",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=6021",
        file_ext="pdf",
        page_count=40,
        sections=[
            ParsedSection(
                section_id="book3-2026#11.4.2.1",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 11",
                article_ref="11.4.2.1",
                title="Barebow Riser and Weights",
                body=(
                    "For barebow division, the unbraced bow complete with permitted accessories "
                    "must pass through a 12.2cm ring. " + ("Detailed specification. " * 60)
                ),
                page_start=15,
                page_end=16,
                referenced_articles=[],
                order_index=0,
            ),
            ParsedSection(
                section_id="book3-2026#11.4.2.1.1",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 11",
                article_ref="11.4.2.1.1",
                title="Permitted Barebow Weights",
                body="Weights may only be attached to the lower riser below the grip.",
                page_start=16,
                page_end=16,
                referenced_articles=[],
                order_index=1,
            ),
            ParsedSection(
                section_id="book3-2026#14.2.1",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 14",
                article_ref="14.2.1",
                title="Bouncer and Pass-Through Arrows",
                body=(
                    "A bouncer or pass-through arrow shall be scored according to the unmarked "
                    "hole if confirmed by a judge."
                ),
                page_start=25,
                page_end=25,
                referenced_articles=[],
                order_index=2,
            ),
            ParsedSection(
                section_id="book3-2026#12.1.1",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 12",
                article_ref="12.1.1",
                title="Bowstring and Finger Protection",
                body=(
                    "The bowstring may have serving and a lip mark. "
                    "Finger protection tab is allowed."
                ),
                page_start=18,
                page_end=18,
                referenced_articles=[],
                order_index=3,
            ),
        ],
    )

    book3_hist = ParsedDocument(
        doc_id="book3-2024",
        title="EN-Book_3_-_2024-01-15_Version",
        language="en",
        category="rulebook",
        status="historical",
        book="3",
        version_date="2024-01-15",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2024-01-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=5021",
        file_ext="pdf",
        page_count=38,
        sections=[
            ParsedSection(
                section_id="book3-2024#11.4.2.1",
                doc_id="book3-2024",
                language="en",
                category="rulebook",
                status="historical",
                book="3",
                chapter="Chapter 11",
                article_ref="11.4.2.1",
                title="Historical Barebow Rule",
                body="Old barebow weights wording from 2024.",
                page_start=14,
                page_end=14,
                order_index=0,
            ),
        ],
    )

    book3_diff = ParsedDocument(
        doc_id="book3-diff-2026",
        title="EN-Book_3_-_Difference_2026-08-15_Version",
        language="en",
        category="rulebook_diff",
        status="reference",
        book="3",
        version_date="2026-08-15",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=6099",
        file_ext="pdf",
        page_count=5,
        sections=[
            ParsedSection(
                section_id="book3-diff-2026#0000",
                doc_id="book3-diff-2026",
                language="en",
                category="rulebook_diff",
                status="reference",
                book="3",
                article_ref="11.4.2.1",
                title="Amendment to Barebow Weights",
                body="Updated barebow weights clarification effective 2026-08-15.",
                page_start=1,
                page_end=1,
                order_index=0,
            ),
        ],
    )

    interp_active = ParsedDocument(
        doc_id="interp-2026-1",
        title="2026_Barebow_Weights_Interpretation",
        language="en",
        category="interpretation",
        status="active",
        book=None,
        version_date="2026-07-01",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7010",
        file_ext="pdf",
        page_count=1,
        sections=[
            ParsedSection(
                section_id="interp-2026-1#0000",
                doc_id="interp-2026-1",
                language="en",
                category="interpretation",
                status="active",
                book=None,
                title="Interpretation: Barebow Integrated Dampers",
                body=(
                    "Under Book 3, Art. 11.4.2.1, integrated dampers on barebow "
                    "weights are legal."
                ),
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, Art. 11.4.2.1"],
                order_index=0,
            ),
        ],
    )

    interp_inactive = ParsedDocument(
        doc_id="interp-2022-inactive",
        title="Inactive_Interpretations_2022-08-15",
        language="en",
        category="interpretation",
        status="inactive",
        book=None,
        version_date="2022-08-15",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=4010",
        file_ext="pdf",
        page_count=2,
        sections=[
            ParsedSection(
                section_id="interp-2022-inactive#0000",
                doc_id="interp-2022-inactive",
                language="en",
                category="interpretation",
                status="inactive",
                book=None,
                title="Inactive Barebow Interpretation",
                body="Superseded interpretation regarding barebow weights (11.4.2.1).",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, Art. 11.4.2.1"],
                order_index=0,
            ),
        ],
    )

    bylaw_active = ParsedDocument(
        doc_id="bylaw-2026-1",
        title="Bylaw_11_4_2_1_Update",
        language="en",
        category="bylaw",
        status="active",
        book="3",
        version_date="2026-05-01",
        source_dir_id="66",
        source_path="Rules/Bylaws/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7020",
        file_ext="pdf",
        page_count=1,
        sections=[
            ParsedSection(
                section_id="bylaw-2026-1#0000",
                doc_id="bylaw-2026-1",
                language="en",
                category="bylaw",
                status="active",
                book="3",
                title="Bylaw on Barebow Ring Check",
                body="Bylaw amending Book 3, 11.4.2.1 ring inspection procedure.",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, 11.4.2.1"],
                order_index=0,
            ),
        ],
    )

    interp_es = ParsedDocument(
        doc_id="rfeta-1792",
        title="23 DEC 06 — CAMUFLAJE",
        language="es",
        category="interpretation",
        status="active",
        book=None,
        version_date="2023-12-19",
        source_dir_id="rfeta-ano-2023",
        source_path="RFETA/Reglas_de_Tiro/Interpretaciones/ano-2023",
        source_url="https://www.federarco.es/normativas-reglamentos/reglas-de-tiro/interpretaciones/ano-2023/1792-23-dec-06/file",
        file_ext="pdf",
        page_count=2,
        sections=[
            ParsedSection(
                section_id="rfeta-1792#0000",
                doc_id="rfeta-1792",
                language="es",
                category="interpretation",
                status="active",
                book=None,
                title="23 DEC 06 — CAMUFLAJE",
                body="Libro 3, Capítulo 11, Artículo 11.4.2.1 sobre camuflaje y arco desnudo.",
                page_start=1,
                page_end=2,
                referenced_articles=["Book 3, 11.4.2.1"],
                order_index=0,
            ),
        ],
    )

    docs = [
        book3_active,
        book3_hist,
        book3_diff,
        interp_active,
        interp_inactive,
        bylaw_active,
        interp_es,
    ]
    entries = []
    for d in docs:
        rel = save_parsed_document(d, parsed_dir)
        entries.append(
            ManifestEntry(
                doc_id=d.doc_id,
                title=d.title,
                language=d.language,
                category=d.category,
                status=d.status,
                book=d.book,
                version_date=d.version_date,
                uploaded_at=d.uploaded_at,
                source_url=d.source_url,
                file_ext=d.file_ext,
                parsed_path=rel,
                parse_status="parsed",
                section_count=len(d.sections),
            )
        )

    manifest = Manifest(
        corpus_version="2026-08-15",
        latest_rulebook_version="2026-08-15",
        default_language="en",
        available_languages=["en", "es"],
        detected_languages_upstream=["en", "es", "fr"],
        last_synced_at="2026-12-06T12:00:00Z",
        documents=entries,
    )
    save_manifest(manifest, data_dir / "manifest.json")


def test_missing_manifest_returns_index_not_ready(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    engine = RulesSearchEngine(data_dir)
    res = engine.get_corpus_info()
    assert res["error_code"] == "INDEX_NOT_READY"


def test_get_corpus_info_returns_counts_and_metadata(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_full_corpus(data_dir)
    engine = RulesSearchEngine(data_dir)

    info = engine.get_corpus_info()
    assert info["corpus_version"] == "2026-08-15"
    assert info["latest_rulebook_version"] == "2026-08-15"
    assert info["corpus_language"] == "en"
    assert info["default_language"] == "en"
    assert info["available_languages"] == ["en", "es"]
    assert info["detected_languages_upstream"] == ["en", "es", "fr"]
    assert info["search_mode"] == "hybrid_lexical"
    assert "official_language_notice" in info
    assert info["counts_by_category"]["rulebook"] == 2
    assert info["counts_by_category"]["rulebook_diff"] == 1
    assert info["counts_by_category"]["interpretation"] == 3
    assert info["counts_by_category"]["bylaw"] == 1


def test_get_article_returns_full_text_children_and_active_links(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_full_corpus(data_dir)
    engine = RulesSearchEngine(data_dir)

    res = engine.get_article("Art. 11.4.2.1.", book="3")

    assert res["corpus_version"] == "2026-08-15"
    assert res["corpus_language"] == "en"
    assert res["available_languages"] == ["en", "es"]
    assert "official_language_notice" in res
    assert res["article"]["article_ref"] == "11.4.2.1"
    # Full text must NOT be truncated
    assert len(res["article"]["body"]) > 1200
    assert any(c["article_ref"] == "11.4.2.1.1" for c in res["child_sections"])

    interp_ids = [item["doc_id"] for item in res["linked_interpretations"]]
    assert interp_ids == ["interp-2026-1"]  # inactive interpretation excluded

    bylaw_ids = [item["doc_id"] for item in res["linked_bylaws"]]
    assert bylaw_ids == ["bylaw-2026-1"]


def test_get_article_not_found_and_language_errors(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_full_corpus(data_dir)
    engine = RulesSearchEngine(data_dir)

    not_found = engine.get_article("999.999")
    assert not_found["error_code"] == "ARTICLE_NOT_FOUND"

    bad_lang = engine.search_rules("barebow", language="de")
    assert bad_lang["error_code"] == "LANGUAGE_NOT_AVAILABLE"
    assert bad_lang["available_languages"] == ["en", "es"]

    es_only = engine.search_rules("camuflaje", language="es")
    assert [r["doc_id"] for r in es_only["results"]] == ["rfeta-1792"]
    assert es_only["results"][0]["language"] == "es"

    both_langs = engine.search_interpretations(article_ref="11.4.2.1", language="all")
    assert {r["doc_id"] for r in both_langs["results"]} == {"interp-2026-1", "rfeta-1792"}

    listed_all = engine.list_documents(category="interpretation", status="active", language="all")
    assert {d["doc_id"] for d in listed_all["documents"]} == {"interp-2026-1", "rfeta-1792"}


def test_get_article_prefers_full_body_and_tightens_linked_items(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    parsed_dir = data_dir / "parsed"

    book3 = ParsedDocument(
        doc_id="book3-2026",
        title="EN-Book_3_-_2026-08-15_Version",
        language="en",
        category="rulebook",
        status="active",
        book="3",
        version_date="2026-08-15",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=7778",
        file_ext="pdf",
        page_count=40,
        sections=[
            ParsedSection(
                section_id="book3-2026#toc13.3",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                article_ref="13.3",
                title="LOSING THE SCORE OF AN ARROW: ................................. 27",
                body="13.3. LOSING THE SCORE OF AN ARROW: ................................. 27",
                page_start=2,
                page_end=2,
                order_index=0,
            ),
            ParsedSection(
                section_id="book3-2026#0149",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 13",
                article_ref="13.3",
                title="Losing the Score of an Arrow:",
                body="Full rule text for losing the score of an arrow in competition.",
                page_start=29,
                page_end=30,
                order_index=1,
            ),
            ParsedSection(
                section_id="book3-2026#22.2.3",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 22",
                article_ref="22.2.3",
                title="Scoring extra arrows",
                body="Only the lowest value arrows shall be scored.",
                page_start=32,
                page_end=32,
                order_index=2,
            ),
        ],
    )

    compendium_bylaw = ParsedDocument(
        doc_id="bylaw-compendium",
        title="Antidoping Code Compendium",
        language="en",
        category="bylaw",
        status="active",
        book=None,
        version_date="2025-01-01",
        source_dir_id="66",
        source_path="Rules/Bylaws/English/2023-2025",
        source_url="https://extranet.worldarchery.sport/documents/?id=1255",
        file_ext="pdf",
        page_count=50,
        sections=[
            ParsedSection(
                section_id="bylaw-compendium#0",
                doc_id="bylaw-compendium",
                language="en",
                category="bylaw",
                status="active",
                book=None,
                title="Antidoping Code Compendium",
                body="Unrelated code " + ("x " * 1000),
                page_start=1,
                page_end=50,
                referenced_articles=["22.2.3"] + [f"99.{i}" for i in range(1, 27)],
                order_index=0,
            ),
        ],
    )

    wrong_book_interp = ParsedDocument(
        doc_id="interp-book4-only",
        title="Book 4 Equipment Only",
        language="en",
        category="interpretation",
        status="active",
        book=None,
        version_date="2024-01-01",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=8001",
        file_ext="pdf",
        page_count=1,
        sections=[
            ParsedSection(
                section_id="interp-book4-only#0",
                doc_id="interp-book4-only",
                language="en",
                category="interpretation",
                status="active",
                book=None,
                title="Book 4 Equipment Only",
                body="Under Book 4 and Art. 22.2.3 specifically.",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 4, 1.1", "22.2.3"],
                order_index=0,
            ),
        ],
    )

    parent_only_interp = ParsedDocument(
        doc_id="interp-parent-22-2",
        title="Parent 22.2 Sight Ruling",
        language="en",
        category="interpretation",
        status="active",
        book=None,
        version_date="2024-05-01",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=8002",
        file_ext="pdf",
        page_count=1,
        sections=[
            ParsedSection(
                section_id="interp-parent-22-2#0",
                doc_id="interp-parent-22-2",
                language="en",
                category="interpretation",
                status="active",
                book=None,
                title="Parent 22.2 Sight Ruling",
                body="Ruling strictly for Art. 22.2.",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, 22.2"],
                order_index=0,
            ),
        ],
    )

    many_matching_interps = [
        ParsedDocument(
            doc_id=f"interp-match-{i:02d}",
            title=f"Matching Interp {i:02d}",
            language="en",
            category="interpretation",
            status="active",
            book=None,
            version_date=f"2025-01-{i + 1:02d}",
            source_dir_id="48",
            source_path="Rules/Interpretations/English",
            source_url=f"https://extranet.worldarchery.sport/documents/?id={9000 + i}",
            file_ext="pdf",
            page_count=1,
            sections=[
                ParsedSection(
                    section_id=f"interp-match-{i:02d}#0",
                    doc_id=f"interp-match-{i:02d}",
                    language="en",
                    category="interpretation",
                    status="active",
                    book=None,
                    title=f"Matching Interp {i:02d}",
                    body="Long ruling body " + ("detail " * 250),
                    page_start=1,
                    page_end=1,
                    referenced_articles=["Book 3, 22.2.3"],
                    order_index=0,
                ),
            ],
        )
        for i in range(12)
    ]

    all_docs = [
        book3,
        compendium_bylaw,
        wrong_book_interp,
        parent_only_interp,
        *many_matching_interps,
    ]
    entries = []
    for d in all_docs:
        rel = save_parsed_document(d, parsed_dir)
        entries.append(
            ManifestEntry(
                doc_id=d.doc_id,
                title=d.title,
                language=d.language,
                category=d.category,
                status=d.status,
                book=d.book,
                version_date=d.version_date,
                source_url=d.source_url,
                file_ext=d.file_ext,
                parsed_path=rel,
                parse_status="parsed",
                section_count=len(d.sections),
            )
        )
    save_manifest(
        Manifest(
            corpus_version="2026-08-15",
            latest_rulebook_version="2026-08-15",
            documents=entries,
        ),
        data_dir / "manifest.json",
    )

    engine = RulesSearchEngine(data_dir)
    art_13 = engine.get_article("13.3", book="3")
    assert art_13["article"]["section_id"] == "book3-2026#0149"
    assert art_13["article"]["page_start"] == 29

    art_22 = engine.get_article("22.2.3", book="3")
    linked_ids = {item["doc_id"] for item in art_22["linked_interpretations"]}
    bylaw_ids = {item["doc_id"] for item in art_22["linked_bylaws"]}
    assert "bylaw-compendium" not in bylaw_ids
    assert "interp-book4-only" not in linked_ids
    assert "interp-parent-22-2" not in linked_ids
    assert len(art_22["linked_interpretations"]) == 10
    for item in art_22["linked_interpretations"]:
        assert len(item["body"]) <= 1200
        assert item["truncated"] is True


def test_search_rules_spanish_glossary_and_active_filtering(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_full_corpus(data_dir)
    engine = RulesSearchEngine(data_dir)

    res = engine.search_rules("arco desnudo pesos")
    assert res["results"]
    assert any("barebow" in r["title"].lower() for r in res["results"])
    # Must exclude rulebook_diff, historical, and inactive when status="active"
    for item in res["results"]:
        assert item["status"] == "active"
        assert item["category"] not in {"rulebook_diff", "historical", "inactive"}
        assert len(item["snippet"]) <= 1200

    # Other glossary mappings
    bouncer = engine.search_rules("flecha rebotada")
    assert any(r["article_ref"] == "14.2.1" for r in bouncer["results"])

    bowstring = engine.search_rules("cuerda dactilera")
    assert any(r["article_ref"] == "12.1.1" for r in bowstring["results"])


def test_search_rules_fts5_sanitization_never_raises(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_full_corpus(data_dir)
    engine = RulesSearchEngine(data_dir)

    for tricky in ['"11.4.2-1"', "(test)", "cuerda:", 'barebow* "AND" OR (foo)']:
        res = engine.search_rules(tricky)
        assert "error_code" not in res or res["error_code"] == "INVALID_QUERY"
        assert "results" in res or "error_code" in res

    empty_res = engine.search_rules("   ")
    assert empty_res["error_code"] == "INVALID_QUERY"

    bad_limit = engine.search_rules("barebow", limit=99)
    assert bad_limit["error_code"] == "INVALID_QUERY"

    exact_first = engine.search_rules("14.2.1")
    assert exact_first["results"][0]["article_ref"] == "14.2.1"

    hist = engine.get_article("11.4.2.1", book="3", version_date="2024-01-15")
    assert hist["article"]["status"] == "historical"
    assert hist["article"]["version_date"] == "2024-01-15"


def test_search_interpretations_and_recent_changes_and_list_documents(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_full_corpus(data_dir)
    engine = RulesSearchEngine(data_dir)

    invalid_interp = engine.search_interpretations()
    assert invalid_interp["error_code"] == "INVALID_QUERY"

    active_interps = engine.search_interpretations(article_ref="11.4.2.1")
    assert [r["doc_id"] for r in active_interps["results"]] == ["interp-2026-1"]

    all_interps = engine.search_interpretations(
        article_ref="11.4.2.1", include_inactive=True
    )
    assert {r["doc_id"] for r in all_interps["results"]} == {
        "interp-2026-1",
        "interp-2022-inactive",
    }

    changes = engine.get_recent_changes()
    assert len(changes["results"]) == 1
    assert changes["results"][0]["category"] == "rulebook_diff"
    assert changes["results"][0]["doc_id"] == "book3-diff-2026"

    listed = engine.list_documents(category="rulebook", status="active")
    assert [d["doc_id"] for d in listed["documents"]] == ["book3-2026"]
