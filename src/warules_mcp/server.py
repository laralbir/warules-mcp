"""MCP server exposing World Archery rules, interpretations, bylaws, and changes."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from warules_mcp.search import RulesSearchEngine
from warules_mcp.semantic import EmbeddingProvider

SERVER_NAME = "World Archery Rules (warules-mcp)"

SERVER_INSTRUCTIONS = (
    "You are connected to the official World Archery Rules MCP server (warules-mcp).\n"
    "CRITICAL CORPUS LANGUAGE & VERSION RULES:\n"
    '1. The binding World Archery Rulebook and normative documents are indexed in ENGLISH ("en"). '
    'When "es" is listed in available_languages (check get_corpus_info), Spanish documents from '
    "RFETA (federarco.es) are also indexed under language=\"es\": both Spanish translations of "
    'World Archery Interpretations (category="interpretation") and RFETA national regulations, '
    'rules, and guides (category="rfeta_regulation"). In case of any discrepancy between a Spanish '
    "translation of WA rules and the English World Archery text, the English text is strictly "
    "controlling and binding.\n"
    "2. If the user asks in Spanish or any other language, translate/expand key archery terms "
    'into official English terminology when calling search tools (e.g., "arco desnudo" -> '
    '"barebow", "flecha rebotada" -> "bouncer", "traspasa" -> "pass-through") or pass '
    'language="all" to retrieve both English rules and RFETA Spanish interpretations.\n'
    "3. Always answer in the user's language, citing the exact Book, Article number, document "
    "status (active/historical/inactive), corpus_version date, language, and source_url, and "
    "explicitly clarify that the binding World Archery text is in English.\n"
    "4. For any specific article lookup, verify linked active Interpretations and Bylaws "
    "returned by get_article or search_interpretations before giving a ruling. Note that some "
    "older active Interpretations predate World Archery article renumberings (especially in Book "
    "4), so verify topic alignment with the current article text before citing an older "
    "interpretation on a renumbered clause."
)


def create_server(
    data_dir: Path | None = None,
    semantic_provider: EmbeddingProvider | None = None,
) -> MCPServer:
    """Create and configure the warules-mcp MCPServer with all six tools."""
    resolved_data_dir = (
        Path(data_dir)
        if data_dir is not None
        else Path(os.getenv("WARULES_DATA_DIR", "data"))
    )
    server = MCPServer(name=SERVER_NAME, instructions=SERVER_INSTRUCTIONS)
    engine = RulesSearchEngine(resolved_data_dir, semantic_provider=semantic_provider)

    @server.tool()
    def get_corpus_info() -> dict[str, Any]:
        """Return corpus version, available languages, search mode, and document counts."""
        return engine.get_corpus_info()

    @server.tool()
    def search_rules(
        query: str,
        book: str | None = None,
        category: str | None = None,
        status: str = "active",
        language: str = "en",
        include_interpretations: bool = True,
        limit: int = 8,
    ) -> dict[str, Any]:
        """Search World Archery rules, interpretations, bylaws, policies, and appeals."""
        return engine.search_rules(
            query=query,
            book=book,
            category=category,
            status=status,
            language=language,
            include_interpretations=include_interpretations,
            limit=limit,
        )

    @server.tool()
    def get_article(
        article_ref: str,
        book: str | None = None,
        version_date: str | None = None,
        language: str = "en",
    ) -> dict[str, Any]:
        """Return the full text of a rulebook article along with linked active items."""
        return engine.get_article(
            article_ref=article_ref,
            book=book,
            version_date=version_date,
            language=language,
        )

    @server.tool()
    def search_interpretations(
        query: str | None = None,
        article_ref: str | None = None,
        include_inactive: bool = False,
        language: str = "en",
        limit: int = 8,
    ) -> dict[str, Any]:
        """Search official World Archery Interpretations by text query or article reference."""
        return engine.search_interpretations(
            query=query,
            article_ref=article_ref,
            include_inactive=include_inactive,
            language=language,
            limit=limit,
        )

    @server.tool()
    def get_recent_changes(
        book: str | None = None,
        version_date: str | None = None,
        query: str | None = None,
        language: str = "en",
        limit: int = 10,
    ) -> dict[str, Any]:
        """Query rulebook_diff documents to inspect what changed in an official edition."""
        return engine.get_recent_changes(
            book=book,
            version_date=version_date,
            query=query,
            language=language,
            limit=limit,
        )

    @server.tool()
    def list_documents(
        category: str | None = None,
        status: str | None = "active",
        book: str | None = None,
        language: str = "en",
    ) -> dict[str, Any]:
        """List indexed World Archery documents filtered by category, status, or book."""
        return engine.list_documents(
            category=category,
            status=status,
            book=book,
            language=language,
        )

    return server


def run_server(
    data_dir: Path | None = None,
    transport: Literal["stdio", "streamable-http"] = "stdio",
    host: str = "127.0.0.1",
    port: int = 8000,
) -> None:
    """Run the warules-mcp server over stdio or streamable-http transport."""
    server = create_server(data_dir=data_dir)
    if transport == "streamable-http":
        server.run(transport="streamable-http", host=host, port=port)
    else:
        server.run(transport="stdio")
