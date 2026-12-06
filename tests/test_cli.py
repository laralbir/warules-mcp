"""Tests for the warules-mcp command-line interface."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from warules_mcp.cli import build_parser, main
from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.storage import save_manifest, save_parsed_document
from warules_mcp.sync import SyncSummary


def _seed_corpus(data_dir: Path) -> None:
    doc = ParsedDocument(
        doc_id="extranet-300",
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
        sha256="abc123",
        page_count=1,
        sections=[
            ParsedSection(
                section_id="extranet-300#11.1.2",
                doc_id="extranet-300",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                article_ref="11.1.2",
                title="Barebow Division",
                body="Barebow ring 12.2 cm.",
                page_start=1,
                page_end=1,
                order_index=0,
            )
        ],
    )
    relpath = save_parsed_document(doc, data_dir / "parsed")
    save_manifest(
        Manifest(
            corpus_version="2026-08-15",
            latest_rulebook_version="2026-08-15",
            last_synced_at="2026-12-06T12:00:00Z",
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
                    sha256=doc.sha256,
                    parsed_path=relpath,
                    parse_status=doc.parse_status,
                    section_count=1,
                )
            ],
        ),
        data_dir / "manifest.json",
    )


def test_parser_flags() -> None:
    parser = build_parser()
    args_sync = parser.parse_args(
        ["sync", "--all-history", "--force", "--include-es", "--data-dir", "/tmp/wa"]
    )
    assert args_sync.command == "sync"
    assert args_sync.all_history is True
    assert args_sync.force is True
    assert args_sync.include_es is True
    assert args_sync.data_dir == Path("/tmp/wa")

    args_reparse = parser.parse_args(["reparse", "--data-dir", "/tmp/wa"])
    assert args_reparse.command == "reparse"
    assert args_reparse.data_dir == Path("/tmp/wa")

    args_serve = parser.parse_args(
        ["serve", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "9090"]
    )
    assert args_serve.command == "serve"
    assert args_serve.transport == "streamable-http"
    assert args_serve.host == "0.0.0.0"
    assert args_serve.port == 9090

    args_export = parser.parse_args(["export-web"])
    assert args_export.command == "export-web"
    assert args_export.out == Path("dist/web")
    assert args_export.web_src == Path("web")

    args_export_custom = parser.parse_args(
        ["export-web", "--out", "/tmp/out", "--data-dir", "/tmp/data", "--web-src", "/tmp/web"]
    )
    assert args_export_custom.out == Path("/tmp/out")
    assert args_export_custom.data_dir == Path("/tmp/data")
    assert args_export_custom.web_src == Path("/tmp/web")


def test_cli_build_index_and_status(tmp_data_dirs: dict[str, Path], capsys: object) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_corpus(data_dir)

    rc = main(["build-index", "--data-dir", str(data_dir)])
    assert rc == 0
    assert (data_dir / "index" / "warules.db").exists()
    build_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert build_out["status"] == "ok"

    rc_status = main(["status", "--data-dir", str(data_dir)])
    assert rc_status == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    payload = json.loads(captured.out)
    assert payload["corpus_version"] == "2026-08-15"
    assert payload["default_language"] == "en"


def test_cli_status_without_manifest_returns_nonzero(
    tmp_data_dirs: dict[str, Path], capsys: object
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    rc = main(["status", "--data-dir", str(data_dir)])
    assert rc == 1
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    payload = json.loads(captured.out)
    assert payload["error_code"] == "INDEX_NOT_READY"


def test_cli_sync_invokes_sync_rules(tmp_data_dirs: dict[str, Path], capsys: object) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    fake_summary = SyncSummary(
        corpus_version="2026-08-15",
        total_discovered=5,
        processed_count=4,
        downloaded_count=3,
        skipped_count=1,
        unsupported_count=1,
        error_count=0,
        manifest_path=str(data_dir / "manifest.json"),
        db_path=str(data_dir / "index" / "warules.db"),
    )
    with patch("warules_mcp.cli.sync_rules", new=AsyncMock(return_value=fake_summary)) as mocked:
        rc = main(["sync", "--latest-only", "--force", "--include-es", "--data-dir", str(data_dir)])
    assert rc == 0
    mocked.assert_awaited_once_with(
        data_dir=data_dir,
        latest_only=True,
        force=True,
        include_rfeta_es=True,
    )
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    out = json.loads(captured.out)
    assert out["corpus_version"] == "2026-08-15"
    assert out["downloaded_count"] == 3


def test_cli_reparse_invokes_reparse_local(
    tmp_data_dirs: dict[str, Path], capsys: object
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    fake_res = {
        "corpus_version": "2026-08-15",
        "total_documents": 1,
        "reparsed_count": 1,
        "missing_raw_count": 0,
        "error_count": 0,
        "manifest_path": str(data_dir / "manifest.json"),
        "db_path": str(data_dir / "index" / "warules.db"),
    }
    with patch("warules_mcp.cli.reparse_local", return_value=fake_res) as mocked:
        rc = main(["reparse", "--data-dir", str(data_dir)])
    assert rc == 0
    mocked.assert_called_once_with(data_dir)
    payload = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert payload["reparsed_count"] == 1


def test_cli_serve_invokes_run_server(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    with patch("warules_mcp.cli.run_server", new=MagicMock()) as mocked:
        rc = main(
            [
                "serve",
                "--transport",
                "streamable-http",
                "--host",
                "0.0.0.0",
                "--port",
                "8080",
                "--data-dir",
                str(data_dir),
            ]
        )
    assert rc == 0
    mocked.assert_called_once_with(
        data_dir=data_dir,
        transport="streamable-http",
        host="0.0.0.0",
        port=8080,
    )


def test_cli_export_web_success(tmp_data_dirs: dict[str, Path], capsys: object) -> None:
    root = tmp_data_dirs["root"]
    data_dir = root / "data"
    web_src = root / "web"
    out_dir = root / "dist" / "web"
    _seed_corpus(data_dir)
    web_src.mkdir(parents=True, exist_ok=True)
    (web_src / "index.html").write_text("<html></html>\n", encoding="utf-8")

    rc = main(
        [
            "export-web",
            "--out",
            str(out_dir),
            "--data-dir",
            str(data_dir),
            "--web-src",
            str(web_src),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert payload["corpus_version"] == "2026-08-15"
    assert payload["db_filename"] == "warules.db"
    assert payload["db_size_bytes"] > 0
    assert payload["out_dir"] == str(out_dir)
    assert (out_dir / "index.html").exists()
    assert (out_dir / "data" / "warules.db").exists()
    assert (out_dir / "data" / "corpus-meta.json").exists()


def test_cli_export_web_missing_manifest_returns_error(
    tmp_data_dirs: dict[str, Path], capsys: object
) -> None:
    root = tmp_data_dirs["root"]
    data_dir = root / "data"
    web_src = root / "web"
    out_dir = root / "dist" / "web"
    web_src.mkdir(parents=True, exist_ok=True)
    (web_src / "index.html").write_text("<html></html>\n", encoding="utf-8")

    rc = main(
        [
            "export-web",
            "--out",
            str(out_dir),
            "--data-dir",
            str(data_dir),
            "--web-src",
            str(web_src),
        ]
    )
    assert rc == 1
    payload = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert payload["error_code"] == "EXPORT_FAILED"
    assert "manifest.json" in payload["message"]
