"""Tests for static web bundle export (T15)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from warules_mcp.index_builder import build_index
from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.storage import dump_deterministic_json, save_manifest, save_parsed_document
from warules_mcp.web_export import export_web


def _seed_corpus(data_dir: Path) -> None:
    rulebook_doc = ParsedDocument(
        doc_id="book3-2026",
        title="EN-Book 3 - 2026-08-15 Version",
        language="en",
        category="rulebook",
        status="active",
        book="3",
        version_date="2026-08-15",
        source_dir_id="1419",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url="https://documents.worldarchery.sport/book3.pdf",
        file_ext="pdf",
        sha256="rulebook-sha",
        page_count=10,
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
                title="Barebow Riser and Ring",
                body="The unbraced barebow must pass through a 12.2 cm ring.",
                page_start=5,
                page_end=5,
                referenced_articles=[],
                order_index=0,
            )
        ],
    )
    interp_doc = ParsedDocument(
        doc_id="interp-2026-01",
        title="Interpretation Book 3 11.4.2.1",
        language="en",
        category="interpretation",
        status="active",
        book="3",
        version_date="2026-09-01",
        source_dir_id="48",
        source_path="Rules/Interpretations/EN",
        source_url="https://documents.worldarchery.sport/interp1.pdf",
        file_ext="pdf",
        sha256="interp-sha",
        page_count=2,
        sections=[
            ParsedSection(
                section_id="interp-2026-01#1",
                doc_id="interp-2026-01",
                language="en",
                category="interpretation",
                status="active",
                book="3",
                article_ref="11.4.2.1",
                title="Damper weight inside 12.2 cm ring",
                body="Weights mounted to the riser are legal if the bow passes the 12.2 cm ring.",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, Art. 11.4.2.1"],
                order_index=0,
            )
        ],
    )

    rel_rb = save_parsed_document(rulebook_doc, data_dir / "parsed")
    rel_interp = save_parsed_document(interp_doc, data_dir / "parsed")

    manifest = Manifest(
        corpus_version="2026-08-15",
        latest_rulebook_version="2026-08-15",
        default_language="en",
        available_languages=["en"],
        detected_languages_upstream=["en", "fr"],
        last_synced_at="2026-12-06T11:50:00Z",
        documents=[
            ManifestEntry(
                doc_id=rulebook_doc.doc_id,
                title=rulebook_doc.title,
                language=rulebook_doc.language,
                category=rulebook_doc.category,
                status=rulebook_doc.status,
                book=rulebook_doc.book,
                version_date=rulebook_doc.version_date,
                source_url=rulebook_doc.source_url,
                file_ext=rulebook_doc.file_ext,
                sha256=rulebook_doc.sha256,
                parsed_path=rel_rb,
                parse_status=rulebook_doc.parse_status,
                section_count=1,
            ),
            ManifestEntry(
                doc_id=interp_doc.doc_id,
                title=interp_doc.title,
                language=interp_doc.language,
                category=interp_doc.category,
                status=interp_doc.status,
                book=interp_doc.book,
                version_date=interp_doc.version_date,
                source_url=interp_doc.source_url,
                file_ext=interp_doc.file_ext,
                sha256=interp_doc.sha256,
                parsed_path=rel_interp,
                parse_status=interp_doc.parse_status,
                section_count=1,
            ),
        ],
    )
    save_manifest(manifest, data_dir / "manifest.json")


def _seed_web_src(web_dir: Path) -> None:
    (web_dir / "assets").mkdir(parents=True, exist_ok=True)
    (web_dir / "index.html").write_text("<html><body>WA Rules</body></html>\n", encoding="utf-8")
    (web_dir / "app.js").write_text("console.log('warules');\n", encoding="utf-8")
    (web_dir / "assets" / "styles.css").write_text("body { margin: 0; }\n", encoding="utf-8")


def test_export_web_creates_bundle_and_deterministic_meta(tmp_data_dirs: dict[str, Path]) -> None:
    root = tmp_data_dirs["root"]
    data_dir = root / "data"
    web_src = root / "web"
    out_dir = root / "dist" / "web"
    _seed_corpus(data_dir)
    _seed_web_src(web_src)

    result = export_web(data_dir=data_dir, out_dir=out_dir, web_src=web_src)

    assert (out_dir / "index.html").read_text(encoding="utf-8") == (
        web_src / "index.html"
    ).read_text(encoding="utf-8")
    assert (out_dir / "app.js").exists()
    assert (out_dir / "assets" / "styles.css").exists()

    out_db = out_dir / "data" / "warules.db"
    meta_path = out_dir / "data" / "corpus-meta.json"
    assert out_db.exists()
    assert meta_path.exists()

    raw_meta_text = meta_path.read_text(encoding="utf-8")
    meta = json.loads(raw_meta_text)
    assert raw_meta_text == dump_deterministic_json(meta)

    assert set(meta.keys()) == {
        "corpus_version",
        "default_language",
        "available_languages",
        "detected_languages_upstream",
        "last_synced_at",
        "official_language_notice",
        "counts_by_category",
        "db_filename",
        "db_size_bytes",
    }
    assert meta["corpus_version"] == "2026-08-15"
    assert meta["default_language"] == "en"
    assert meta["available_languages"] == ["en"]
    assert meta["detected_languages_upstream"] == ["en", "fr"]
    assert meta["last_synced_at"] == "2026-12-06T11:50:00Z"
    assert "English" in meta["official_language_notice"]
    assert meta["counts_by_category"] == {"interpretation": 1, "rulebook": 1}
    assert meta["db_filename"] == "warules.db"
    assert meta["db_size_bytes"] == out_db.stat().st_size > 0

    assert result["out_dir"] == str(out_dir)
    for key, value in meta.items():
        assert result[key] == value


def test_export_web_delete_journal_mode_and_no_wal_shm(tmp_data_dirs: dict[str, Path]) -> None:
    root = tmp_data_dirs["root"]
    data_dir = root / "data"
    web_src = root / "web"
    out_dir = root / "dist" / "web"
    _seed_corpus(data_dir)
    _seed_web_src(web_src)

    # Put source DB into WAL mode first to ensure export converts cleanly to DELETE
    src_db = build_index(data_dir)
    src_conn = sqlite3.connect(src_db)
    src_conn.execute("PRAGMA journal_mode = WAL;")
    src_conn.commit()
    src_conn.close()

    export_web(data_dir=data_dir, out_dir=out_dir, web_src=web_src)

    out_db = out_dir / "data" / "warules.db"
    assert not (out_dir / "data" / "warules.db-wal").exists()
    assert not (out_dir / "data" / "warules.db-shm").exists()
    assert not (out_dir / "data" / "warules.db.tmp").exists()

    conn = sqlite3.connect(out_db)
    try:
        journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        page_size = conn.execute("PRAGMA page_size;").fetchone()[0]
    finally:
        conn.close()

    assert journal_mode.lower() == "delete"
    assert page_size == 4096


def test_export_web_drops_optional_section_embeddings(tmp_data_dirs: dict[str, Path]) -> None:
    root = tmp_data_dirs["root"]
    data_dir = root / "data"
    web_src = root / "web"
    out_dir = root / "dist" / "web"
    _seed_corpus(data_dir)
    _seed_web_src(web_src)

    src_db = build_index(data_dir)
    src_conn = sqlite3.connect(src_db)
    src_conn.execute(
        "CREATE TABLE section_embeddings (section_rowid INTEGER PRIMARY KEY, embedding BLOB);"
    )
    src_conn.execute("INSERT INTO section_embeddings VALUES (1, zeroblob(16));")
    src_conn.commit()
    src_conn.close()

    export_web(data_dir=data_dir, out_dir=out_dir, web_src=web_src)

    out_conn = sqlite3.connect(out_dir / "data" / "warules.db")
    try:
        exported_row = out_conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'section_embeddings'"
        ).fetchone()
    finally:
        out_conn.close()
    assert exported_row is None

    # Source database must keep its optional embeddings table untouched
    check_src = sqlite3.connect(src_db)
    try:
        src_row = check_src.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'section_embeddings'"
        ).fetchone()
    finally:
        check_src.close()
    assert src_row is not None


def test_export_web_readonly_fts5_and_cross_references(tmp_data_dirs: dict[str, Path]) -> None:
    root = tmp_data_dirs["root"]
    data_dir = root / "data"
    web_src = root / "web"
    out_dir = root / "dist" / "web"
    _seed_corpus(data_dir)
    _seed_web_src(web_src)

    export_web(data_dir=data_dir, out_dir=out_dir, web_src=web_src)
    out_db = out_dir / "data" / "warules.db"

    ro_conn = sqlite3.connect(f"file:{out_db}?mode=ro", uri=True)
    try:
        fts_rows = ro_conn.execute(
            "SELECT section_id FROM sections_fts WHERE sections_fts MATCH ?",
            ('"barebow"',),
        ).fetchall()
        xref_rows = ro_conn.execute(
            "SELECT source_section_id, target_article_ref, target_book, relation_type "
            "FROM cross_references"
        ).fetchall()
    finally:
        ro_conn.close()

    assert [r[0] for r in fts_rows] == ["book3-2026#11.4.2.1"]
    assert xref_rows == [("interp-2026-01#1", "11.4.2.1", "3", "interprets")]


def test_export_web_errors_and_default_web_src_resolution(
    tmp_data_dirs: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_data_dirs["root"]
    data_dir = root / "data"
    out_dir = root / "dist" / "web"

    # Missing manifest.json
    with pytest.raises(FileNotFoundError):
        export_web(data_dir=data_dir, out_dir=out_dir, web_src=root / "web")

    _seed_corpus(data_dir)

    # Explicit missing web_src
    with pytest.raises(FileNotFoundError):
        export_web(data_dir=data_dir, out_dir=out_dir, web_src=root / "nonexistent-web")

    # Implicit web_src=None when neither data_dir.parent/web nor cwd/web exists
    monkeypatch.chdir(root)
    with pytest.raises(FileNotFoundError):
        export_web(data_dir=data_dir, out_dir=out_dir, web_src=None)

    # Implicit web_src=None resolves sibling data_dir.parent / "web"
    _seed_web_src(root / "web")
    result = export_web(data_dir=data_dir, out_dir=out_dir, web_src=None)
    assert Path(result["out_dir"]) == out_dir
    assert (out_dir / "index.html").exists()


def test_web_styles_hides_hidden_attribute() -> None:
    styles_path = Path(__file__).resolve().parent.parent / "web" / "styles.css"
    css = styles_path.read_text(encoding="utf-8")
    assert "[hidden]" in css
    assert "display: none !important;" in css
