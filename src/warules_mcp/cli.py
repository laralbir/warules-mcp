"""Command-line interface for warules-mcp."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections.abc import Sequence
from pathlib import Path

from warules_mcp.index_builder import build_index
from warules_mcp.search import RulesSearchEngine
from warules_mcp.server import run_server
from warules_mcp.sync import reparse_local, sync_rules
from warules_mcp.web_export import export_web


def _default_data_dir() -> Path:
    return Path(os.getenv("WARULES_DATA_DIR", "data"))


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the warules-mcp CLI."""
    parser = argparse.ArgumentParser(
        prog="warules-mcp",
        description="World Archery Rules MCP server and document pipeline.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    sync_cmd = subparsers.add_parser(
        "sync",
        help="Download and parse World Archery documents from ?dir=47.",
    )
    scope_group = sync_cmd.add_mutually_exclusive_group()
    scope_group.add_argument(
        "--latest-only",
        action="store_true",
        help="Keep only the latest Rulebook version plus active/reference documents (default).",
    )
    scope_group.add_argument(
        "--all-history",
        action="store_true",
        help="Include all historical Rulebook versions.",
    )
    sync_cmd.add_argument(
        "--force",
        action="store_true",
        help="Force re-download and re-parse even if metadata matches.",
    )
    sync_cmd.add_argument(
        "--include-es",
        action="store_true",
        help="Also crawl and index RFETA official Spanish WA interpretations (federarco.es).",
    )
    sync_cmd.add_argument(
        "--data-dir",
        type=Path,
        default=_default_data_dir(),
        help="Base data directory (default: ./data or WARULES_DATA_DIR).",
    )

    reparse_cmd = subparsers.add_parser(
        "reparse",
        help="Re-parse cached PDFs under data/raw/ and rebuild data/index/warules.db.",
    )
    reparse_cmd.add_argument(
        "--data-dir",
        type=Path,
        default=_default_data_dir(),
        help="Base data directory (default: ./data or WARULES_DATA_DIR).",
    )

    build_cmd = subparsers.add_parser(
        "build-index",
        help="Rebuild data/index/warules.db from data/parsed/ without network.",
    )
    build_cmd.add_argument(
        "--data-dir",
        type=Path,
        default=_default_data_dir(),
        help="Base data directory (default: ./data or WARULES_DATA_DIR).",
    )

    status_cmd = subparsers.add_parser(
        "status",
        help="Show current corpus version, language, and indexed document counts.",
    )
    status_cmd.add_argument(
        "--data-dir",
        type=Path,
        default=_default_data_dir(),
        help="Base data directory (default: ./data or WARULES_DATA_DIR).",
    )

    serve_cmd = subparsers.add_parser(
        "serve",
        help="Start the World Archery Rules MCP server.",
    )
    serve_cmd.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
        help="MCP transport protocol (default: stdio).",
    )
    serve_cmd.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host for streamable-http transport (default: 127.0.0.1).",
    )
    serve_cmd.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Bind port for streamable-http transport (default: 8000).",
    )
    serve_cmd.add_argument(
        "--data-dir",
        type=Path,
        default=_default_data_dir(),
        help="Base data directory (default: ./data or WARULES_DATA_DIR).",
    )

    export_cmd = subparsers.add_parser(
        "export-web",
        help="Export static web bundle (HTML/JS/CSS + SQLite DB) for GitHub Pages.",
    )
    export_cmd.add_argument(
        "--out",
        type=Path,
        default=Path("dist/web"),
        help="Output directory for the static web bundle (default: dist/web).",
    )
    export_cmd.add_argument(
        "--data-dir",
        type=Path,
        default=_default_data_dir(),
        help="Base data directory (default: ./data or WARULES_DATA_DIR).",
    )
    export_cmd.add_argument(
        "--web-src",
        type=Path,
        default=Path("web"),
        help="Source directory containing static web files (default: web).",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the warules-mcp CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "sync":
        latest_only = not args.all_history
        summary = asyncio.run(
            sync_rules(
                data_dir=args.data_dir,
                latest_only=latest_only,
                force=args.force,
                include_rfeta_es=args.include_es,
            )
        )
        print(json.dumps(summary.model_dump(mode="json"), ensure_ascii=False, indent=2))
        return 0 if summary.error_count == 0 else 1

    if args.command == "reparse":
        try:
            result = reparse_local(args.data_dir)
        except FileNotFoundError as exc:
            print(
                json.dumps(
                    {
                        "error_code": "INDEX_NOT_READY",
                        "message": str(exc),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["error_count"] == 0 else 1

    if args.command == "build-index":
        try:
            db_path = build_index(args.data_dir)
        except FileNotFoundError as exc:
            print(
                json.dumps(
                    {
                        "error_code": "INDEX_NOT_READY",
                        "message": str(exc),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1
        print(json.dumps({"db_path": str(db_path), "status": "ok"}, ensure_ascii=False, indent=2))
        return 0

    if args.command == "status":
        engine = RulesSearchEngine(args.data_dir)
        info = engine.get_corpus_info()
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0 if "error_code" not in info else 1

    if args.command == "serve":
        run_server(
            data_dir=args.data_dir,
            transport=args.transport,
            host=args.host,
            port=args.port,
        )
        return 0

    if args.command == "export-web":
        try:
            result = export_web(
                data_dir=args.data_dir,
                out_dir=args.out,
                web_src=args.web_src,
            )
        except FileNotFoundError as exc:
            print(
                json.dumps(
                    {
                        "error_code": "EXPORT_FAILED",
                        "message": str(exc),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
