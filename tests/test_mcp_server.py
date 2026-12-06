"""Tests for the FastMCP/MCPServer interface (T11)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

from mcp.types import CallToolResult

from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.server import SERVER_NAME, create_server, run_server
from warules_mcp.storage import save_manifest, save_parsed_document


def _extract_tool_payload(result: CallToolResult) -> dict[str, Any]:
    """Extract JSON dict payload from MCPServer.call_tool CallToolResult."""
    assert not result.is_error
    if result.structured_content is not None:
        return dict(result.structured_content)
    assert result.content
    first = result.content[0]
    text = getattr(first, "text", None)
    assert isinstance(text, str)
    return dict(json.loads(text))


def _seed_mcp_corpus(data_dir: Path) -> None:
    """Populate data_dir with representative active, historical, diff, and interpretation docs."""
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
                section_id="book3-2026#11.1.2",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 11",
                article_ref="11.1.2",
                title="Barebow Division Equipment and Weights",
                body=(
                    "For the barebow division, the unbraced bow complete with permitted "
                    "accessories and weights must pass through a hole or ring with a 12.2cm "
                    "inside diameter. Multi-colour risers and integrated weights are regulated."
                ),
                page_start=12,
                page_end=13,
                referenced_articles=[],
                order_index=0,
            ),
            ParsedSection(
                section_id="book3-2026#11.1.2.1",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 11",
                article_ref="11.1.2.1",
                title="Barebow Riser Weights",
                body="Additional weights may be added to the lower part of the riser.",
                page_start=13,
                page_end=13,
                referenced_articles=[],
                order_index=1,
            ),
            ParsedSection(
                section_id="book3-2026#14.2.5",
                doc_id="book3-2026",
                language="en",
                category="rulebook",
                status="active",
                book="3",
                chapter="Chapter 14",
                article_ref="14.2.5",
                title="Bouncer and Pass-Through Arrows",
                body=(
                    "A bouncer or pass-through arrow shall be scored according to the "
                    "unmarked hole in the target face when confirmed by a judge."
                ),
                page_start=25,
                page_end=25,
                referenced_articles=[],
                order_index=2,
            ),
        ],
    )

    book3_diff = ParsedDocument(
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
        source_url="https://extranet.worldarchery.sport/documents/?id=6022",
        file_ext="pdf",
        page_count=4,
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
                title="2026 Change: Barebow Weights Clarification",
                body="Clarified barebow riser weight attachment and 12.2cm ring check.",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, 11.1.2"],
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
        source_url="https://extranet.worldarchery.sport/documents/?id=7001",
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
                    "Interpretation regarding Book 3, Art. 11.1.2: barebow weights attached "
                    "to the lower riser must not feature shock-absorbing dampers."
                ),
                page_start=1,
                page_end=2,
                referenced_articles=["Book 3, 11.1.2"],
                order_index=0,
            ),
        ],
    )

    interp_inactive = ParsedDocument(
        doc_id="interp-inactive-2022",
        title="Inactive_Interpretations_2022-08-15",
        language="en",
        category="interpretation",
        status="inactive",
        book=None,
        version_date="2022-08-15",
        uploaded_at="2022-08-15 08:00",
        source_dir_id="48",
        source_path="Rules/Interpretations/English",
        source_url="https://extranet.worldarchery.sport/documents/?id=7099",
        file_ext="pdf",
        page_count=5,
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
                title="Archived Barebow Weight Ruling",
                body="Superseded interpretation for barebow weights under Book 3, Art. 11.1.2.",
                page_start=1,
                page_end=1,
                referenced_articles=["Book 3, 11.1.2"],
                order_index=0,
            ),
        ],
    )

    docs = [book3_active, book3_diff, interp_barebow, interp_inactive]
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
        last_synced_at="2026-12-06T11:50:00Z",
        documents=entries,
    )
    save_manifest(manifest, data_dir / "manifest.json")


async def test_server_metadata_instructions_and_tool_list(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_mcp_corpus(data_dir)

    server = create_server(data_dir=data_dir)
    assert server.name == SERVER_NAME
    assert server.instructions is not None
    assert "ENGLISH" in server.instructions
    assert '"en"' in server.instructions
    assert "barebow" in server.instructions
    assert "corpus_version" in server.instructions

    tools = await server.list_tools()
    tool_names = {tool.name for tool in tools}
    assert tool_names == {
        "get_corpus_info",
        "search_rules",
        "get_article",
        "search_interpretations",
        "get_recent_changes",
        "list_documents",
    }


async def test_mcp_tools_end_to_end(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_mcp_corpus(data_dir)
    server = create_server(data_dir=data_dir)

    # 1. get_corpus_info
    corpus_info = _extract_tool_payload(await server.call_tool("get_corpus_info", {}))
    assert corpus_info["corpus_version"] == "2026-08-15"
    assert corpus_info["default_language"] == "en"
    assert corpus_info["available_languages"] == ["en"]
    assert corpus_info["counts_by_category"]["rulebook"] == 1
    assert corpus_info["counts_by_category"]["rulebook_diff"] == 1

    # 2. search_rules in Spanish and English
    es_search = _extract_tool_payload(
        await server.call_tool("search_rules", {"query": "arco desnudo pesos"})
    )
    assert es_search["total"] >= 1
    assert es_search["corpus_version"] == "2026-08-15"
    assert any(r["article_ref"] == "11.1.2" for r in es_search["results"])
    assert all(r["category"] != "rulebook_diff" for r in es_search["results"])
    assert all(r["status"] == "active" for r in es_search["results"])

    en_search = _extract_tool_payload(
        await server.call_tool("search_rules", {"query": "barebow weights 12.2cm"})
    )
    assert en_search["total"] >= 1
    assert en_search["results"][0]["article_ref"] == "11.1.2"

    # 3. search_rules with unavailable language -> LANGUAGE_NOT_AVAILABLE
    lang_err = _extract_tool_payload(
        await server.call_tool("search_rules", {"query": "barebow", "language": "es"})
    )
    assert lang_err["error_code"] == "LANGUAGE_NOT_AVAILABLE"
    assert lang_err["requested_language"] == "es"
    assert lang_err["available_languages"] == ["en"]

    # 4. get_article existing (with linked active interpretations) & missing
    art_ok = _extract_tool_payload(
        await server.call_tool("get_article", {"article_ref": "11.1.2", "book": "3"})
    )
    assert art_ok["article"]["article_ref"] == "11.1.2"
    assert "12.2cm" in art_ok["article"]["body"]
    assert len(art_ok["child_sections"]) == 1
    assert len(art_ok["linked_interpretations"]) == 1
    assert art_ok["linked_interpretations"][0]["doc_id"] == "interp-barebow-weights"

    art_missing = _extract_tool_payload(
        await server.call_tool("get_article", {"article_ref": "999.999"})
    )
    assert art_missing["error_code"] == "ARTICLE_NOT_FOUND"

    # 5. search_interpretations
    interp_res = _extract_tool_payload(
        await server.call_tool("search_interpretations", {"article_ref": "Book 3, 11.1.2"})
    )
    assert interp_res["total"] == 1
    assert interp_res["results"][0]["doc_id"] == "interp-barebow-weights"

    interp_with_inactive = _extract_tool_payload(
        await server.call_tool(
            "search_interpretations",
            {"article_ref": "11.1.2", "include_inactive": True},
        )
    )
    assert interp_with_inactive["total"] == 2

    # 6. get_recent_changes -> only rulebook_diff
    changes = _extract_tool_payload(await server.call_tool("get_recent_changes", {"book": "3"}))
    assert changes["total"] == 1
    assert all(r["category"] == "rulebook_diff" for r in changes["results"])
    assert changes["results"][0]["doc_id"] == "book3-diff-2026"

    # 7. list_documents
    docs_active = _extract_tool_payload(await server.call_tool("list_documents", {}))
    assert docs_active["total"] == 2
    assert {d["doc_id"] for d in docs_active["documents"]} == {
        "book3-2026",
        "interp-barebow-weights",
    }

    docs_diffs = _extract_tool_payload(
        await server.call_tool(
            "list_documents", {"category": "rulebook_diff", "status": None}
        )
    )
    assert docs_diffs["total"] == 1
    assert docs_diffs["documents"][0]["doc_id"] == "book3-diff-2026"


async def test_server_without_manifest_returns_index_not_ready(tmp_path: Path) -> None:
    empty_data_dir = tmp_path / "empty_data"
    empty_data_dir.mkdir(parents=True, exist_ok=True)

    # Creating the server on an uninitialized directory must not raise.
    server = create_server(data_dir=empty_data_dir)

    corpus_info = _extract_tool_payload(await server.call_tool("get_corpus_info", {}))
    assert corpus_info["error_code"] == "INDEX_NOT_READY"

    search_res = _extract_tool_payload(
        await server.call_tool("search_rules", {"query": "barebow"})
    )
    assert search_res["error_code"] == "INDEX_NOT_READY"


async def test_create_server_uses_warules_data_dir_env(
    tmp_data_dirs: dict[str, Path], monkeypatch: Any
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    _seed_mcp_corpus(data_dir)
    monkeypatch.setenv("WARULES_DATA_DIR", str(data_dir))

    server = create_server()
    info = _extract_tool_payload(await server.call_tool("get_corpus_info", {}))
    assert info["corpus_version"] == "2026-08-15"


def test_run_server_transports(tmp_data_dirs: dict[str, Path]) -> None:
    data_dir = tmp_data_dirs["root"] / "data"

    with patch("warules_mcp.server.MCPServer.run") as mock_run:
        run_server(data_dir=data_dir, transport="stdio")
        mock_run.assert_called_once_with(transport="stdio")

    with patch("warules_mcp.server.MCPServer.run") as mock_run:
        run_server(
            data_dir=data_dir,
            transport="streamable-http",
            host="0.0.0.0",
            port=9000,
        )
        mock_run.assert_called_once_with(
            transport="streamable-http",
            host="0.0.0.0",
            port=9000,
        )
