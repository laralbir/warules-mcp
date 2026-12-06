"""Atomic SQLite + FTS5 index builder from persisted JSON artifacts."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from warules_mcp.models import ParsedDocument, parse_book_and_article
from warules_mcp.semantic import is_semantic_enabled
from warules_mcp.storage import (
    compute_manifest_hash,
    load_all_parsed_documents,
    load_manifest,
    load_parsed_document,
)

_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    language TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    book TEXT,
    version_date TEXT,
    period TEXT,
    uploaded_at TEXT,
    source_url TEXT NOT NULL,
    parsed_path TEXT,
    parse_status TEXT NOT NULL,
    sha256 TEXT
);

CREATE INDEX IF NOT EXISTS idx_documents_filter
    ON documents(language, category, status, book, version_date);

CREATE TABLE IF NOT EXISTS sections (
    rowid INTEGER PRIMARY KEY AUTOINCREMENT,
    section_id TEXT UNIQUE NOT NULL,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    book TEXT,
    chapter TEXT,
    article_ref TEXT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    order_index INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sections_lookup
    ON sections(language, status, book, article_ref);

CREATE TABLE IF NOT EXISTS cross_references (
    source_section_id TEXT NOT NULL REFERENCES sections(section_id) ON DELETE CASCADE,
    target_article_ref TEXT NOT NULL,
    target_book TEXT,
    relation_type TEXT NOT NULL,
    PRIMARY KEY (source_section_id, target_article_ref, relation_type)
);

CREATE INDEX IF NOT EXISTS idx_cross_refs_target
    ON cross_references(target_article_ref, target_book);

CREATE VIRTUAL TABLE IF NOT EXISTS sections_fts USING fts5(
    section_id UNINDEXED,
    article_ref,
    title,
    body,
    book UNINDEXED,
    language UNINDEXED,
    category UNINDEXED,
    status UNINDEXED,
    tokenize = 'porter unicode61'
);
"""


def _load_parsed_doc_map(
    data_dir: Path, parsed_paths: list[str | None]
) -> dict[str, ParsedDocument]:
    """Load parsed documents from data/parsed/ keyed by doc_id."""
    parsed_root = data_dir / "parsed"
    docs_by_id = {doc.doc_id: doc for doc in load_all_parsed_documents(parsed_root)}
    for relpath in parsed_paths:
        if not relpath:
            continue
        candidate = parsed_root / relpath
        if candidate.exists():
            doc = load_parsed_document(candidate)
            docs_by_id.setdefault(doc.doc_id, doc)
    return docs_by_id


def build_index(data_dir: Path) -> Path:
    """Build data/index/warules.db atomically from manifest.json and parsed JSONs."""
    data_dir = Path(data_dir)
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    manifest = load_manifest(manifest_path)
    manifest_hash = compute_manifest_hash(manifest_path)
    docs_by_id = _load_parsed_doc_map(
        data_dir, [entry.parsed_path for entry in manifest.documents]
    )

    index_dir = data_dir / "index"
    index_dir.mkdir(parents=True, exist_ok=True)
    db_path = index_dir / "warules.db"
    tmp_path = index_dir / "warules.db.tmp"
    tmp_path.unlink(missing_ok=True)

    conn = sqlite3.connect(tmp_path)
    try:
        conn.executescript(_SCHEMA_SQL)

        metadata_rows = [
            ("corpus_version", manifest.corpus_version or ""),
            ("latest_rulebook_version", manifest.latest_rulebook_version or ""),
            ("manifest_hash", manifest_hash),
            ("default_language", manifest.default_language),
            ("available_languages", json.dumps(manifest.available_languages)),
            ("detected_languages_upstream", json.dumps(manifest.detected_languages_upstream)),
            ("last_synced_at", manifest.last_synced_at or ""),
            ("search_mode", "hybrid_semantic" if is_semantic_enabled() else "hybrid_lexical"),
        ]
        conn.executemany(
            "INSERT INTO metadata(key, value) VALUES (?, ?)",
            metadata_rows,
        )

        for entry in manifest.documents:
            conn.execute(
                """
                INSERT INTO documents(
                    doc_id, title, language, category, status, book,
                    version_date, period, uploaded_at, source_url,
                    parsed_path, parse_status, sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.doc_id,
                    entry.title,
                    entry.language,
                    entry.category,
                    entry.status,
                    entry.book,
                    entry.version_date,
                    entry.period,
                    entry.uploaded_at,
                    entry.source_url,
                    entry.parsed_path,
                    entry.parse_status,
                    entry.sha256,
                ),
            )

            doc = docs_by_id.get(entry.doc_id)
            if doc is None:
                continue

            relation_type = "interprets" if doc.category == "interpretation" else "amends_or_cites"
            ordered_sections = sorted(doc.sections, key=lambda s: s.order_index)
            for section in ordered_sections:
                conn.execute(
                    """
                    INSERT INTO sections(
                        section_id, doc_id, language, category, status,
                        book, chapter, article_ref, title, body,
                        page_start, page_end, order_index
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        section.section_id,
                        section.doc_id,
                        section.language,
                        section.category,
                        section.status,
                        section.book,
                        section.chapter,
                        section.article_ref,
                        section.title,
                        section.body,
                        section.page_start,
                        section.page_end,
                        section.order_index,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO sections_fts(
                        section_id, article_ref, title, body,
                        book, language, category, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        section.section_id,
                        section.article_ref or "",
                        section.title,
                        section.body,
                        section.book or "",
                        section.language,
                        section.category,
                        section.status,
                    ),
                )
                for raw_ref in section.referenced_articles:
                    target_book, target_article_ref = parse_book_and_article(raw_ref)
                    if target_article_ref is None:
                        continue
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO cross_references(
                            source_section_id, target_article_ref, target_book, relation_type
                        ) VALUES (?, ?, ?, ?)
                        """,
                        (
                            section.section_id,
                            target_article_ref,
                            target_book,
                            relation_type,
                        ),
                    )

        conn.commit()
    except Exception:
        conn.close()
        tmp_path.unlink(missing_ok=True)
        raise

    conn.close()
    os.replace(tmp_path, db_path)
    return db_path


def ensure_index_fresh(data_dir: Path) -> Path:
    """Ensure warules.db exists and matches manifest.json SHA-256, rebuilding if stale."""
    data_dir = Path(data_dir)
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    expected_hash = compute_manifest_hash(manifest_path)
    db_path = data_dir / "index" / "warules.db"
    if not db_path.exists():
        return build_index(data_dir)

    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT value FROM metadata WHERE key = 'manifest_hash'"
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return build_index(data_dir)

    if row is None or row[0] != expected_hash:
        return build_index(data_dir)
    return db_path
