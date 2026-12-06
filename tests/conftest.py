"""Shared pytest fixtures for warules-mcp."""

from pathlib import Path

import pytest


@pytest.fixture
def tmp_data_dirs(tmp_path: Path) -> dict[str, Path]:
    """Create isolated data directories for parsed JSON, raw PDFs, and SQLite index."""
    raw_dir = tmp_path / "data" / "raw"
    parsed_dir = tmp_path / "data" / "parsed"
    index_dir = tmp_path / "data" / "index"
    raw_dir.mkdir(parents=True, exist_ok=True)
    parsed_dir.mkdir(parents=True, exist_ok=True)
    index_dir.mkdir(parents=True, exist_ok=True)
    return {
        "root": tmp_path,
        "raw": raw_dir,
        "parsed": parsed_dir,
        "index": index_dir,
        "manifest": tmp_path / "data" / "manifest.json",
        "db": index_dir / "warules.db",
    }
