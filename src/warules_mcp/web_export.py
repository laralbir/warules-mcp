"""Static web bundle exporter for GitHub Pages (@sqlite.org/sqlite-wasm)."""

from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from warules_mcp.index_builder import ensure_index_fresh
from warules_mcp.search import RulesSearchEngine
from warules_mcp.storage import dump_deterministic_json


def _resolve_web_src(data_dir: Path, web_src: Path | None) -> Path:
    """Resolve and validate the static web assets directory."""
    if web_src is not None:
        resolved = Path(web_src)
        if not resolved.is_dir():
            raise FileNotFoundError(f"Web source directory not found: {resolved}")
        return resolved

    candidates = [data_dir.parent / "web", Path("web")]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError(
        f"Web source directory not found (checked {candidates[0]} and {candidates[1]})."
    )


def _unlink_sqlite_sidecars(db_path: Path) -> None:
    """Remove any residual SQLite journal/WAL/SHM sidecar files."""
    for suffix in ("-wal", "-shm", "-journal"):
        Path(f"{db_path}{suffix}").unlink(missing_ok=True)


def _try_load_sqlite_vec(conn: sqlite3.Connection) -> None:
    """Load sqlite-vec if available so virtual vec0 tables can be dropped cleanly."""
    try:
        import sqlite_vec  # type: ignore[import-not-found]

        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
    except (ImportError, sqlite3.Error, AttributeError):
        pass


def _prepare_static_sqlite(source_db_path: Path, out_db_path: Path) -> None:
    """Copy source SQLite index atomically and optimize it as a single-file read-only DB."""
    tmp_db_path = out_db_path.with_name(f"{out_db_path.name}.tmp")
    tmp_db_path.unlink(missing_ok=True)
    _unlink_sqlite_sidecars(tmp_db_path)

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = sqlite3.connect(source_db_path)
        dst_conn = sqlite3.connect(tmp_db_path, isolation_level=None)
        src_conn.backup(dst_conn)
        src_conn.close()
        src_conn = None

        _try_load_sqlite_vec(dst_conn)
        dst_conn.execute("DROP TABLE IF EXISTS section_embeddings;")
        dst_conn.execute("PRAGMA journal_mode = DELETE;")
        dst_conn.execute("PRAGMA page_size = 4096;")
        dst_conn.execute("VACUUM;")
        dst_conn.close()
        dst_conn = None

        _unlink_sqlite_sidecars(tmp_db_path)
        os.replace(tmp_db_path, out_db_path)
        _unlink_sqlite_sidecars(out_db_path)
    except Exception:
        if src_conn is not None:
            src_conn.close()
        if dst_conn is not None:
            dst_conn.close()
        tmp_db_path.unlink(missing_ok=True)
        _unlink_sqlite_sidecars(tmp_db_path)
        raise


def export_web(
    data_dir: Path,
    out_dir: Path,
    web_src: Path | None = None,
) -> dict[str, Any]:
    """Export static web assets, compact SQLite DB, and corpus-meta.json to out_dir."""
    data_dir = Path(data_dir)
    out_dir = Path(out_dir)

    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    resolved_web_src = _resolve_web_src(data_dir, web_src)

    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(resolved_web_src, out_dir, dirs_exist_ok=True)

    source_db_path = ensure_index_fresh(data_dir)
    out_data_dir = out_dir / "data"
    out_data_dir.mkdir(parents=True, exist_ok=True)
    out_db_path = out_data_dir / "warules.db"
    _prepare_static_sqlite(source_db_path, out_db_path)

    info = RulesSearchEngine(data_dir).get_corpus_info()
    if "error_code" in info:
        raise RuntimeError(info.get("message", "Failed to read corpus metadata."))

    corpus_meta: dict[str, Any] = {
        "corpus_version": info["corpus_version"],
        "default_language": info["default_language"],
        "available_languages": info["available_languages"],
        "detected_languages_upstream": info["detected_languages_upstream"],
        "last_synced_at": info["last_synced_at"],
        "official_language_notice": info["official_language_notice"],
        "counts_by_category": info["counts_by_category"],
        "db_filename": "warules.db",
        "db_size_bytes": out_db_path.stat().st_size,
    }

    meta_path = out_data_dir / "corpus-meta.json"
    tmp_meta_path = out_data_dir / "corpus-meta.json.tmp"
    tmp_meta_path.write_text(dump_deterministic_json(corpus_meta), encoding="utf-8")
    os.replace(tmp_meta_path, meta_path)

    return {
        **corpus_meta,
        "out_dir": str(out_dir),
    }
