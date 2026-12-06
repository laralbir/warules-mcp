"""Tests for atomic SQLite + FTS5 index building and freshness checks (T08)."""

import json
import sqlite3
from pathlib import Path

import pytest

from warules_mcp.index_builder import build_index, ensure_index_fresh
from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.storage import compute_manifest_hash, save_manifest, save_parsed_document


def _seed_corpus(data_dir: Path) -> tuple[Path, Manifest]:
    """Create a representative parsed corpus and manifest under data_dir."""
    parsed_dir = data_dir / "parsed"

    book3 = ParsedDocument(
        doc_id="extranet-book3-2026",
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
        page_count=50,
        sections=[
            ParsedSection(
                section_id="extranet-book3-2026#11.4.2.1",
                doc_id="extranet-book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 11",
                article_ref="11.4.2.1",
                title="Barebow Arrow Rest and Weights",
                body="The barebow may have weights attached to the lower part of the riser.",
                page_start=12,
                page_end=12,
                referenced_articles=["11.4.2"],
                order_index=0,
            ),
        ],
    )
    interp = ParsedDocument(
        doc_id="extranet-interp-barebow",
        title="Barebow_Weights_Interpretation",
        language="en",
        category="interpretation",
        status="active",
        book=None,
        version_date="2026-06-01",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7001",
        file_ext="pdf",
        page_count=2,
        sections=[
            ParsedSection(
                section_id="extranet-interp-barebow#0000",
                doc_id="extranet-interp-barebow",
                language="en",
                category="interpretation",
                status="active",
                book=None,
                chapter=None,
                article_ref=None,
                title="Interpretation on Barebow Weights",
                body="Regarding Book 3, Art. 11.4.2.1, integrated damper weights are permitted.",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, Art. 11.4.2.1", "22.1"],
                order_index=0,
            ),
        ],
    )
    form_doc = ManifestEntry(
        doc_id="extranet-form-1",
        title="Constitution_and_Rules_Form1",
        language="en",
        category="form",
        status="reference",
        source_url="https://extranet.worldarchery.sport/documents/?id=8001",
        file_ext="doc",
        parsed_path=None,
        parse_status="unsupported_format",
        section_count=0,
    )

    book3_rel = save_parsed_document(book3, parsed_dir)
    interp_rel = save_parsed_document(interp, parsed_dir)

    manifest = Manifest(
        corpus_version="2026-08-15",
        latest_rulebook_version="2026-08-15",
        default_language="en",
        available_languages=["en"],
        detected_languages_upstream=["en", "fr"],
        last_synced_at="2026-12-06T12:00:00Z",
        documents=[
            ManifestEntry(
                doc_id=book3.doc_id,
                title=book3.title,
                language=book3.language,
                category=book3.category,
                status=book3.status,
                book=book3.book,
                version_date=book3.version_date,
                source_url=book3.source_url,
                file_ext=book3.file_ext,
                parsed_path=book3_rel,
                parse_status="parsed",
                section_count=len(book3.sections),
            ),
            ManifestEntry(
                doc_id=interp.doc_id,
                title=interp.title,
                language=interp.language,
                category=interp.category,
                status=interp.status,
                book=interp.book,
                version_date=interp.version_date,
                source_url=interp.source_url,
                file_ext=interp.file_ext,
                parsed_path=interp_rel,
                parse_status="parsed",
                section_count=len(interp.sections),
            ),
            form_doc,
        ],
    )
    manifest_path = data_dir / "manifest.json"
    save_manifest(manifest, manifest_path)
    return manifest_path, manifest


def test_build_index_creates_schema_metadata_and_cross_refs(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    manifest_path, _ = _seed_corpus(data_dir)

    db_path = build_index(data_dir)

    assert db_path == data_dir / "index" / "warules.db"
    assert db_path.exists()
    assert not (data_dir / "index" / "warules.db.tmp").exists()

    conn = sqlite3.connect(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            ).fetchall()
        }
        assert {"metadata", "documents", "sections", "cross_references", "sections_fts"} <= tables

        meta = dict(conn.execute("SELECT key, value FROM metadata").fetchall())
        assert meta["corpus_version"] == "2026-08-15"
        assert meta["latest_rulebook_version"] == "2026-08-15"
        assert meta["manifest_hash"] == compute_manifest_hash(manifest_path)
        assert meta["default_language"] == "en"
        assert json.loads(meta["available_languages"]) == ["en"]
        assert json.loads(meta["detected_languages_upstream"]) == ["en", "fr"]
        assert meta["last_synced_at"] == "2026-12-06T12:00:00Z"
        assert meta["search_mode"] == "hybrid_lexical"

        doc_count = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        sec_count = conn.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
        assert doc_count == 3
        assert sec_count == 2

        cross_refs = conn.execute(
            "SELECT source_section_id, target_article_ref, target_book, relation_type "
            "FROM cross_references ORDER BY source_section_id, target_article_ref"
        ).fetchall()
        assert (
            "extranet-interp-barebow#0000",
            "11.4.2.1",
            "3",
            "interprets",
        ) in cross_refs
        assert (
            "extranet-interp-barebow#0000",
            "22.1",
            None,
            "interprets",
        ) in cross_refs
        assert (
            "extranet-book3-2026#11.4.2.1",
            "11.4.2",
            None,
            "amends_or_cites",
        ) in cross_refs

        fts_rows = conn.execute(
            "SELECT section_id FROM sections_fts WHERE sections_fts MATCH 'barebow'"
        ).fetchall()
        assert len(fts_rows) == 2
    finally:
        conn.close()


def test_ensure_index_fresh_raises_when_manifest_missing(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    with pytest.raises(FileNotFoundError):
        ensure_index_fresh(data_dir)


def test_ensure_index_fresh_rebuilds_when_missing_or_manifest_changes(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    manifest_path, manifest = _seed_corpus(data_dir)

    db_path = ensure_index_fresh(data_dir)
    assert db_path.exists()

    # Calling again with identical manifest must not rebuild
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT OR REPLACE INTO metadata(key, value) VALUES ('marker', 'keep')")
    conn.commit()
    conn.close()

    ensure_index_fresh(data_dir)
    conn = sqlite3.connect(db_path)
    marker = conn.execute("SELECT value FROM metadata WHERE key = 'marker'").fetchone()
    conn.close()
    assert marker == ("keep",)

    # Mutate manifest -> hash changes -> automatic rebuild wipes custom marker
    updated = manifest.model_copy(update={"corpus_version": "2026-09-01"})
    save_manifest(updated, manifest_path)

    ensure_index_fresh(data_dir)
    conn = sqlite3.connect(db_path)
    meta = dict(conn.execute("SELECT key, value FROM metadata").fetchall())
    conn.close()
    assert "marker" not in meta
    assert meta["corpus_version"] == "2026-09-01"
    assert meta["manifest_hash"] == compute_manifest_hash(manifest_path)
