"""Tests for optional semantic search and Reciprocal Rank Fusion (T10)."""

from pathlib import Path

import pytest

from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.search import RulesSearchEngine
from warules_mcp.semantic import (
    EmbeddingProvider,
    is_semantic_enabled,
    reciprocal_rank_fusion,
    semantic_search_sections,
)
from warules_mcp.storage import save_manifest, save_parsed_document


class _FakeEmbeddingProvider:
    """Deterministic embedding provider mapping keywords to 3D unit-like vectors."""

    dimension = 3

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            lower = text.lower()
            v0 = 1.0 if ("bouncer" in lower or "rebound" in lower or "rebote" in lower) else 0.0
            v1 = 1.0 if ("barebow" in lower or "weight" in lower) else 0.0
            v2 = 1.0 if ("shoot-off" in lower or "tie" in lower) else 0.0
            vectors.append([v0, v1, v2])
        return vectors


def _seed_semantic_corpus(data_dir: Path) -> None:
    parsed_dir = data_dir / "parsed"
    doc = ParsedDocument(
        doc_id="book3-sem",
        title="EN-Book_3_-_2026-08-15_Version",
        language="en",
        category="rulebook",
        status="active",
        book="3",
        version_date="2026-08-15",
        source_dir_id="47",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://extranet.worldarchery.sport/documents/?id=6021",
        file_ext="pdf",
        page_count=10,
        sections=[
            ParsedSection(
                section_id="book3-sem#14.2.1",
                doc_id="book3-sem",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 14",
                article_ref="14.2.1",
                title="Arrow Bouncing Out",
                body=(
                    "An arrow that hits the target face and rebound drops shall be scored "
                    "if marked."
                ),
                page_start=4,
                page_end=4,
                order_index=0,
            ),
            ParsedSection(
                section_id="book3-sem#11.4.2",
                doc_id="book3-sem",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 11",
                article_ref="11.4.2",
                title="Barebow Weights",
                body="Weights may be attached to the lower part of the barebow riser.",
                page_start=2,
                page_end=2,
                order_index=1,
            ),
            ParsedSection(
                section_id="book3-sem#14.5.1",
                doc_id="book3-sem",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 14",
                article_ref="14.5.1",
                title="Shoot-off Procedure",
                body="In case of a tie, a single arrow shoot-off decides the winner.",
                page_start=6,
                page_end=6,
                order_index=2,
            ),
        ],
    )
    rel = save_parsed_document(doc, parsed_dir)
    manifest = Manifest(
        corpus_version="2026-08-15",
        latest_rulebook_version="2026-08-15",
        default_language="en",
        available_languages=["en"],
        detected_languages_upstream=["en"],
        documents=[
            ManifestEntry(
                doc_id=doc.doc_id,
                title=doc.title,
                language=doc.language,
                category=doc.category,
                status=doc.status,
                book=doc.book,
                version_date=doc.version_date,
                source_url=doc.source_url,
                file_ext=doc.file_ext,
                parsed_path=rel,
                parse_status="parsed",
                section_count=len(doc.sections),
            )
        ],
    )
    save_manifest(manifest, data_dir / "manifest.json")


def test_is_semantic_enabled_false_without_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WARULES_SEMANTIC", raising=False)
    assert is_semantic_enabled() is False


def test_reciprocal_rank_fusion_formula_k60() -> None:
    bm25_rank = ["sec-a", "sec-b", "sec-c"]
    vec_rank = ["sec-b", "sec-d", "sec-a"]

    fused = reciprocal_rank_fusion([bm25_rank, vec_rank], k=60)

    assert pytest.approx(fused["sec-a"]) == 1 / 61 + 1 / 63
    assert pytest.approx(fused["sec-b"]) == 1 / 62 + 1 / 61
    assert pytest.approx(fused["sec-c"]) == 1 / 63
    assert pytest.approx(fused["sec-d"]) == 1 / 62
    assert fused["sec-b"] > fused["sec-a"]


def test_engine_runs_hybrid_lexical_without_semantic_env(
    tmp_data_dirs: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("WARULES_SEMANTIC", raising=False)
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_semantic_corpus(data_dir)

    provider: EmbeddingProvider = _FakeEmbeddingProvider()
    engine = RulesSearchEngine(data_dir, semantic_provider=provider)
    info = engine.get_corpus_info()
    res = engine.search_rules("bouncer arrow")

    assert info["search_mode"] == "hybrid_lexical"
    assert res["search_mode"] == "hybrid_lexical"
    assert res["results"][0]["section_id"] == "book3-sem#14.2.1"


def test_engine_combines_bm25_and_semantic_with_rrf_when_enabled(
    tmp_data_dirs: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WARULES_SEMANTIC", "1")
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_semantic_corpus(data_dir)

    provider = _FakeEmbeddingProvider()
    engine = RulesSearchEngine(data_dir, semantic_provider=provider)

    info = engine.get_corpus_info()
    assert info["search_mode"] == "hybrid_semantic"

    # Query "rebote" triggers lexical glossary ("bouncer") + vector similarity ("rebound")
    res = engine.search_rules("rebote")
    assert res["search_mode"] == "hybrid_semantic"
    assert res["results"][0]["section_id"] == "book3-sem#14.2.1"
    # Score should reflect RRF fusion (e.g. 2 / 61 when rank 1 in both BM25 and vector)
    assert pytest.approx(res["results"][0]["score"]) == 2 / 61


def test_semantic_search_sections_degrades_gracefully_when_disabled(
    tmp_data_dirs: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sqlite3

    monkeypatch.delenv("WARULES_SEMANTIC", raising=False)
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_semantic_corpus(data_dir)
    RulesSearchEngine(data_dir)
    db_path = data_dir / "index" / "warules.db"
    conn = sqlite3.connect(db_path)
    try:
        assert semantic_search_sections(conn, "rebound", provider=None) == []
        assert semantic_search_sections(conn, "rebound", provider=_FakeEmbeddingProvider()) == []
    finally:
        conn.close()
