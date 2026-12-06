"""Hybrid lexical + optional semantic search engine over World Archery rules."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from warules_mcp.index_builder import ensure_index_fresh
from warules_mcp.models import parse_book_and_article
from warules_mcp.semantic import (
    EmbeddingProvider,
    is_semantic_enabled,
    reciprocal_rank_fusion,
    semantic_search_sections,
)

OFFICIAL_LANGUAGE_NOTICE = (
    "World Archery binding rules in v1 are indexed in English ('en')."
)

_SNIPPET_MAX_CHARS = 1200
_LINKED_BODY_MAX_CHARS = 1200
_LINKED_MAX_ITEMS = 10
_COMPENDIUM_REF_THRESHOLD = 25

_BOOK_QUERY_RE = re.compile(r"\b(?:Book|Libro)\s*(?P<book>5\.1|[1-7])\b", re.IGNORECASE)
_ARTICLE_QUERY_RE = re.compile(r"\b(\d+(?:\.\d+){1,4})\b")
_FTS_TOKEN_RE = re.compile(r"[0-9A-Za-zÀ-ÿ]+(?:[.\-][0-9A-Za-zÀ-ÿ]+)*")

# Ordered longest phrase first so multi-word Spanish expressions match before single words.
_ES_EN_GLOSSARY: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("flecha de desempate", ("shoot-off", "shoot off")),
    ("arco desnudo", ("barebow",)),
    ("arco largo", ("longbow",)),
    ("flecha rebotada", ("bouncer", "bounced")),
    ("fallo de equipo", ("equipment failure",)),
    ("tarjeta amarilla", ("yellow card",)),
    ("tarjeta roja", ("red card",)),
    ("poleas", ("compound",)),
    ("compuesto", ("compound",)),
    ("recurvo", ("recurve",)),
    ("rebote", ("bouncer", "bounced")),
    ("traspasa", ("pass-through", "pass through")),
    ("atraviesa", ("pass-through", "pass through")),
    ("cuerda", ("bowstring", "string")),
    ("dactilera", ("tab", "finger protection")),
    ("visor", ("sight",)),
    ("mira", ("sight",)),
    ("estabilizador", ("stabiliser", "stabilizer")),
    ("rotura", ("equipment failure",)),
    ("empate", ("shoot-off", "shoot off")),
    ("desempate", ("shoot-off", "shoot off")),
    ("juez", ("judge",)),
    ("apelación", ("appeal", "jury")),
    ("apelacion", ("appeal", "jury")),
    ("reclamación", ("appeal", "jury")),
    ("reclamacion", ("appeal", "jury")),
    ("camuflaje", ("camouflage", "camo")),
    ("taburete", ("stool",)),
    ("amortiguador", ("damper", "dampener")),
)


def _quote_fts_term(term: str) -> str:
    """Wrap a search term or phrase in safe FTS5 double quotes."""
    escaped = term.replace('"', '""').strip()
    return f'"{escaped}"'


def _build_fts_match_query(raw_query: str) -> str | None:
    """Sanitize query text for FTS5 MATCH and expand Spanish archery terms to English."""
    tokens = _FTS_TOKEN_RE.findall(raw_query)
    normalized_text = " ".join(tok.lower() for tok in tokens)

    terms: list[str] = []
    seen: set[str] = set()

    for tok in tokens:
        lower = tok.lower()
        if lower not in seen:
            seen.add(lower)
            terms.append(_quote_fts_term(tok))

    for es_phrase, en_equivalents in _ES_EN_GLOSSARY:
        if re.search(rf"(?<!\w){re.escape(es_phrase)}(?!\w)", normalized_text):
            for eq in en_equivalents:
                if eq.lower() not in seen:
                    seen.add(eq.lower())
                    terms.append(_quote_fts_term(eq))

    if not terms:
        return None
    return " OR ".join(terms)


def _truncate_snippet(text: str, max_chars: int = _SNIPPET_MAX_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3].rstrip() + "..."


def _extract_structural_hints(
    query: str, explicit_book: str | None
) -> tuple[str | None, list[str]]:
    """Detect explicit book and article references in a free-text query."""
    book = explicit_book
    if book is None:
        book_match = _BOOK_QUERY_RE.search(query)
        if book_match:
            book = book_match.group("book")
    article_refs = list(dict.fromkeys(_ARTICLE_QUERY_RE.findall(query)))
    return book, article_refs


class RulesSearchEngine:
    """Hybrid search engine (Layer 1 structural, Layer 2 BM25, Layer 3 optional RRF)."""

    def __init__(
        self,
        data_dir: Path,
        semantic_provider: EmbeddingProvider | None = None,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.semantic_provider = semantic_provider
        self._db_path: Path | None = None
        try:
            self._db_path = ensure_index_fresh(self.data_dir)
        except FileNotFoundError:
            self._db_path = None

    def _is_semantic_active(self) -> bool:
        if os.getenv("WARULES_SEMANTIC") != "1":
            return False
        if self.semantic_provider is not None:
            return True
        return is_semantic_enabled()

    def _connect(self) -> sqlite3.Connection:
        self._db_path = ensure_index_fresh(self.data_dir)
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _load_metadata(self, conn: sqlite3.Connection) -> dict[str, Any]:
        raw = dict(conn.execute("SELECT key, value FROM metadata").fetchall())
        available_languages = json.loads(raw.get("available_languages", '["en"]'))
        detected_upstream = json.loads(raw.get("detected_languages_upstream", '["en"]'))
        return {
            "corpus_version": raw.get("corpus_version") or None,
            "latest_rulebook_version": raw.get("latest_rulebook_version") or None,
            "default_language": raw.get("default_language") or "en",
            "available_languages": available_languages,
            "detected_languages_upstream": detected_upstream,
            "last_synced_at": raw.get("last_synced_at") or None,
        }

    def _traceability(self, meta: dict[str, Any], language: str) -> dict[str, Any]:
        return {
            "corpus_version": meta["corpus_version"],
            "corpus_language": language,
            "available_languages": meta["available_languages"],
            "official_language_notice": OFFICIAL_LANGUAGE_NOTICE,
        }

    def _index_not_ready_error(self, language: str = "en") -> dict[str, Any]:
        return {
            "error_code": "INDEX_NOT_READY",
            "message": (
                "Corpus index is not initialized (missing manifest.json). "
                "Run `warules-mcp sync`."
            ),
            "corpus_version": None,
            "corpus_language": language,
            "available_languages": [],
            "official_language_notice": OFFICIAL_LANGUAGE_NOTICE,
        }

    def _language_error(
        self, meta: dict[str, Any], requested_language: str
    ) -> dict[str, Any]:
        return {
            "error_code": "LANGUAGE_NOT_AVAILABLE",
            "message": (
                f"Language '{requested_language}' is not available. "
                f"Available languages: {meta['available_languages']}"
            ),
            "requested_language": requested_language,
            **self._traceability(meta, meta["default_language"]),
        }

    def _invalid_query_error(
        self, meta: dict[str, Any], message: str, language: str = "en"
    ) -> dict[str, Any]:
        return {
            "error_code": "INVALID_QUERY",
            "message": message,
            **self._traceability(meta, language),
        }

    def _is_language_valid(self, meta: dict[str, Any], language: str) -> bool:
        return language == "all" or language in meta["available_languages"]

    def _language_clause(self, language: str, alias: str = "s") -> tuple[str | None, list[Any]]:
        if language == "all":
            return None, []
        prefix = f"{alias}." if alias else ""
        return f"{prefix}language = ?", [language]

    def _count_linked_interpretations(
        self,
        conn: sqlite3.Connection,
        article_ref: str | None,
        book: str | None,
        language: str,
    ) -> int:
        if not article_ref:
            return 0
        lang_sql, lang_params = self._language_clause(language, "cs")
        lang_clause = f"AND {lang_sql}" if lang_sql else ""
        row = conn.execute(
            f"""
            SELECT COUNT(DISTINCT cr.source_section_id)
            FROM cross_references cr
            JOIN sections cs ON cs.section_id = cr.source_section_id
            JOIN documents d ON d.doc_id = cs.doc_id
            WHERE cs.category = 'interpretation'
              AND cs.status = 'active'
              AND d.status = 'active'
              {lang_clause}
              AND (cr.target_article_ref = ? OR cr.target_article_ref LIKE ? || '.%')
              AND (
                ? IS NULL
                OR cr.target_book = ?
                OR (
                  cr.target_book IS NULL
                  AND (d.book IS NULL OR d.book = ?)
                  AND NOT EXISTS (
                    SELECT 1 FROM cross_references cr2
                    WHERE cr2.source_section_id = cs.section_id
                      AND cr2.target_book IS NOT NULL
                      AND cr2.target_book != ?
                  )
                  AND (
                    SELECT COUNT(*) FROM cross_references cr3
                    WHERE cr3.source_section_id = cs.section_id
                  ) <= ?
                )
              )
            """,
            (
                *lang_params,
                article_ref,
                article_ref,
                book,
                book,
                book,
                book,
                _COMPENDIUM_REF_THRESHOLD,
            ),
        ).fetchone()
        return int(row[0]) if row else 0

    def _fetch_linked_items(
        self,
        conn: sqlite3.Connection,
        article_ref: str,
        book: str | None,
        language: str,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        lang_sql, lang_params = self._language_clause(language, "cs")
        lang_clause = f"AND {lang_sql}" if lang_sql else ""
        rows = conn.execute(
            f"""
            SELECT DISTINCT
                cs.section_id,
                cs.doc_id,
                cs.language,
                cs.category,
                cs.title,
                d.title AS doc_title,
                cs.article_ref,
                cs.body,
                d.version_date,
                cs.page_start,
                cs.page_end,
                d.source_url,
                cr.relation_type,
                CASE WHEN cr.target_book = ? THEN 0 ELSE 1 END AS book_rank
            FROM cross_references cr
            JOIN sections cs ON cs.section_id = cr.source_section_id
            JOIN documents d ON d.doc_id = cs.doc_id
            WHERE cs.status = 'active'
              AND d.status = 'active'
              {lang_clause}
              AND cs.category IN ('interpretation', 'bylaw')
              AND (cr.target_article_ref = ? OR cr.target_article_ref LIKE ? || '.%')
              AND (
                ? IS NULL
                OR cr.target_book = ?
                OR (
                  cr.target_book IS NULL
                  AND (d.book IS NULL OR d.book = ?)
                  AND NOT EXISTS (
                    SELECT 1 FROM cross_references cr2
                    WHERE cr2.source_section_id = cs.section_id
                      AND cr2.target_book IS NOT NULL
                      AND cr2.target_book != ?
                  )
                  AND (
                    SELECT COUNT(*) FROM cross_references cr3
                    WHERE cr3.source_section_id = cs.section_id
                  ) <= ?
                )
              )
            ORDER BY book_rank, d.version_date DESC, cs.doc_id, cs.order_index
            """,
            (
                book,
                *lang_params,
                article_ref,
                article_ref,
                book,
                book,
                book,
                book,
                _COMPENDIUM_REF_THRESHOLD,
            ),
        ).fetchall()

        interpretations: list[dict[str, Any]] = []
        bylaws: list[dict[str, Any]] = []
        seen_interp: set[str] = set()
        seen_bylaw: set[str] = set()
        for row in rows:
            raw_body = row["body"] or ""
            item = {
                "section_id": row["section_id"],
                "doc_id": row["doc_id"],
                "language": row["language"],
                "title": row["title"],
                "doc_title": row["doc_title"],
                "article_ref": row["article_ref"],
                "body": _truncate_snippet(raw_body, _LINKED_BODY_MAX_CHARS),
                "truncated": len(raw_body) > _LINKED_BODY_MAX_CHARS,
                "version_date": row["version_date"],
                "page_start": row["page_start"],
                "page_end": row["page_end"],
                "source_url": row["source_url"],
                "relation_type": row["relation_type"],
            }
            if row["category"] == "interpretation":
                if (
                    row["section_id"] not in seen_interp
                    and len(interpretations) < _LINKED_MAX_ITEMS
                ):
                    seen_interp.add(row["section_id"])
                    interpretations.append(item)
            elif row["section_id"] not in seen_bylaw and len(bylaws) < _LINKED_MAX_ITEMS:
                seen_bylaw.add(row["section_id"])
                bylaws.append(item)
        return interpretations, bylaws

    def get_corpus_info(self) -> dict[str, Any]:
        """Return general corpus version, language availability, and category counts."""
        try:
            conn = self._connect()
        except FileNotFoundError:
            return self._index_not_ready_error()

        try:
            meta = self._load_metadata(conn)
            counts_rows = conn.execute(
                "SELECT category, COUNT(*) FROM documents GROUP BY category ORDER BY category"
            ).fetchall()
            counts = {row[0]: int(row[1]) for row in counts_rows}
            search_mode = "hybrid_semantic" if self._is_semantic_active() else "hybrid_lexical"
            return {
                "corpus_version": meta["corpus_version"],
                "latest_rulebook_version": meta["latest_rulebook_version"],
                "default_language": meta["default_language"],
                "corpus_language": meta["default_language"],
                "available_languages": meta["available_languages"],
                "detected_languages_upstream": meta["detected_languages_upstream"],
                "last_synced_at": meta["last_synced_at"],
                "search_mode": search_mode,
                "official_language_notice": OFFICIAL_LANGUAGE_NOTICE,
                "counts_by_category": counts,
            }
        finally:
            conn.close()

    def search_rules(
        self,
        query: str,
        book: str | None = None,
        category: str | None = None,
        status: str = "active",
        language: str = "en",
        include_interpretations: bool = True,
        limit: int = 8,
    ) -> dict[str, Any]:
        """Search rules via structural lookup + FTS5 BM25 + optional RRF semantic fusion."""
        try:
            conn = self._connect()
        except FileNotFoundError:
            return self._index_not_ready_error(language)

        try:
            meta = self._load_metadata(conn)
            if not self._is_language_valid(meta, language):
                return self._language_error(meta, language)
            if not query or not query.strip():
                return self._invalid_query_error(meta, "Query must not be empty.", language)
            if limit < 1 or limit > 25:
                return self._invalid_query_error(
                    meta, "Parameter 'limit' must be between 1 and 25.", language
                )

            exclude_categories: tuple[str, ...] = ()
            if status == "active" and category is None:
                exclude_categories = ("rulebook_diff", "form")

            lang_sql, lang_params = self._language_clause(language, "s")

            # Layer 1: structural exact/prefix lookup on detected article references
            hint_book, detected_refs = _extract_structural_hints(query, book)
            exact_ids: list[str] = []
            if detected_refs:
                filter_clauses = ["s.status = ?"]
                params: list[Any] = [status]
                if lang_sql is not None:
                    filter_clauses.append(lang_sql)
                    params.extend(lang_params)
                if hint_book is not None:
                    filter_clauses.append("s.book = ?")
                    params.append(hint_book)
                if category is not None:
                    filter_clauses.append("s.category = ?")
                    params.append(category)
                elif exclude_categories:
                    placeholders = ", ".join("?" for _ in exclude_categories)
                    filter_clauses.append(f"s.category NOT IN ({placeholders})")
                    params.extend(exclude_categories)

                ref_clauses = []
                for ref in detected_refs:
                    ref_clauses.append("(s.article_ref = ? OR s.article_ref LIKE ? || '.%')")
                    params.extend([ref, ref])

                sql = (
                    f"SELECT s.section_id FROM sections s "
                    f"WHERE {' AND '.join(filter_clauses)} AND ({' OR '.join(ref_clauses)}) "
                    f"ORDER BY CASE WHEN s.category = 'rulebook' THEN 0 ELSE 1 END, s.order_index "
                    f"LIMIT ?"
                )
                params.append(limit)
                exact_ids = [row[0] for row in conn.execute(sql, params).fetchall()]

            # Layer 2: FTS5 BM25 search with ES-EN glossary expansion
            fts_query = _build_fts_match_query(query)
            bm25_scores: dict[str, float] = {}
            bm25_ranking: list[str] = []
            if fts_query is not None:
                fts_clauses = [
                    "sections_fts MATCH ?",
                    "s.status = ?",
                ]
                fts_params: list[Any] = [fts_query, status]
                if lang_sql is not None:
                    fts_clauses.append(lang_sql)
                    fts_params.extend(lang_params)
                if book is not None:
                    fts_clauses.append("s.book = ?")
                    fts_params.append(book)
                if category is not None:
                    fts_clauses.append("s.category = ?")
                    fts_params.append(category)
                elif exclude_categories:
                    placeholders = ", ".join("?" for _ in exclude_categories)
                    fts_clauses.append(f"s.category NOT IN ({placeholders})")
                    fts_params.extend(exclude_categories)

                fts_sql = f"""
                    SELECT s.section_id, bm25(sections_fts, 0.0, 5.0, 3.0, 1.0) AS rank_score
                    FROM sections_fts
                    JOIN sections s ON s.section_id = sections_fts.section_id
                    WHERE {' AND '.join(fts_clauses)}
                    ORDER BY rank_score ASC
                    LIMIT ?
                """
                fts_params.append(max(limit * 4, 40))
                for row in conn.execute(fts_sql, fts_params).fetchall():
                    sid = row["section_id"]
                    bm25_ranking.append(sid)
                    bm25_scores[sid] = -float(row["rank_score"])

            # Layer 3: Optional semantic search + RRF
            semantic_active = self._is_semantic_active()
            search_mode = "hybrid_semantic" if semantic_active else "hybrid_lexical"
            final_scores: dict[str, float] = {}

            if semantic_active:
                vec_results = semantic_search_sections(
                    conn,
                    query,
                    provider=self.semantic_provider,
                    language=language,
                    book=book,
                    category=category,
                    status=status,
                    exclude_categories=exclude_categories,
                    limit=max(limit * 4, 40),
                )
                vec_ranking = [sid for sid, _ in vec_results]
                rankings = [r for r in (bm25_ranking, vec_ranking) if r]
                final_scores = reciprocal_rank_fusion(rankings, k=60) if rankings else {}
            else:
                for sid in bm25_ranking:
                    final_scores[sid] = bm25_scores[sid]

            if exact_ids:
                max_score = max(final_scores.values(), default=0.0)
                for idx, sid in enumerate(exact_ids):
                    boosted = max_score + 10.0 - idx * 0.01
                    final_scores[sid] = max(final_scores.get(sid, 0.0), boosted)

            ordered_ids = [
                sid
                for sid, _ in sorted(
                    final_scores.items(), key=lambda item: item[1], reverse=True
                )[:limit]
            ]

            results: list[dict[str, Any]] = []
            if ordered_ids:
                placeholders = ", ".join("?" for _ in ordered_ids)
                rows = conn.execute(
                    f"""
                    SELECT s.section_id, s.doc_id, s.language, s.book, s.chapter, s.article_ref,
                           s.title, s.body, s.category, s.status, d.version_date,
                           s.page_start, s.page_end, d.source_url
                    FROM sections s
                    JOIN documents d ON d.doc_id = s.doc_id
                    WHERE s.section_id IN ({placeholders})
                    """,
                    ordered_ids,
                ).fetchall()
                row_map = {row["section_id"]: row for row in rows}
                for sid in ordered_ids:
                    row = row_map.get(sid)
                    if row is None:
                        continue
                    # Safety guard: when status == "active", never leak historical/inactive/diff
                    if status == "active" and category is None and (
                        row["status"] != "active"
                        or row["category"] in {"rulebook_diff", "form"}
                    ):
                        continue
                    item: dict[str, Any] = {
                        "section_id": row["section_id"],
                        "doc_id": row["doc_id"],
                        "language": row["language"],
                        "book": row["book"],
                        "chapter": row["chapter"],
                        "article_ref": row["article_ref"],
                        "title": row["title"],
                        "snippet": _truncate_snippet(row["body"]),
                        "category": row["category"],
                        "status": row["status"],
                        "version_date": row["version_date"],
                        "page_start": row["page_start"],
                        "page_end": row["page_end"],
                        "source_url": row["source_url"],
                        "score": float(final_scores[sid]),
                    }
                    if include_interpretations:
                        item["linked_interpretations_count"] = self._count_linked_interpretations(
                            conn, row["article_ref"], row["book"], language
                        )
                    results.append(item)

            return {
                "query": query,
                "search_mode": search_mode,
                "total": len(results),
                "results": results,
                **self._traceability(meta, language),
            }
        finally:
            conn.close()

    def get_article(
        self,
        article_ref: str,
        book: str | None = None,
        version_date: str | None = None,
        language: str = "en",
    ) -> dict[str, Any]:
        """Return full untrimmed text of an article, direct child sections, and active links."""
        try:
            conn = self._connect()
        except FileNotFoundError:
            return self._index_not_ready_error(language)

        try:
            meta = self._load_metadata(conn)
            if language not in meta["available_languages"]:
                return self._language_error(meta, language)

            parsed_book, norm_ref = parse_book_and_article(article_ref)
            effective_book = book if book is not None else parsed_book
            if norm_ref is None:
                return self._invalid_query_error(
                    meta, f"Invalid article_ref: '{article_ref}'.", language
                )

            clauses = ["s.language = ?", "s.category != 'rulebook_diff'"]
            params: list[Any] = [language]
            if version_date is not None:
                clauses.append("d.version_date = ?")
                params.append(version_date)
            else:
                clauses.append("s.status = 'active'")
            if effective_book is not None:
                clauses.append("s.book = ?")
                params.append(effective_book)

            exact_sql = f"""
                SELECT s.section_id, s.doc_id, s.book, s.chapter, s.article_ref,
                       s.title, s.body, s.category, s.status, d.version_date,
                       s.page_start, s.page_end, d.source_url
                FROM sections s
                JOIN documents d ON d.doc_id = s.doc_id
                WHERE {' AND '.join(clauses)} AND s.article_ref = ?
                ORDER BY CASE WHEN s.category = 'rulebook' THEN 0 ELSE 1 END,
                         CASE WHEN s.title LIKE '%....%' THEN 1 ELSE 0 END,
                         d.version_date DESC,
                         length(s.body) DESC,
                         s.order_index
                LIMIT 1
            """
            exact_row = conn.execute(exact_sql, [*params, norm_ref]).fetchone()

            child_clauses = list(clauses)
            child_params = list(params)
            if exact_row is not None:
                child_clauses.append("s.doc_id = ?")
                child_params.append(exact_row["doc_id"])
            child_rows = conn.execute(
                f"""
                SELECT s.section_id, s.doc_id, s.book, s.chapter, s.article_ref,
                       s.title, s.body, s.category, s.status, d.version_date,
                       s.page_start, s.page_end, d.source_url
                FROM sections s
                JOIN documents d ON d.doc_id = s.doc_id
                WHERE {' AND '.join(child_clauses)} AND s.article_ref LIKE ? || '.%'
                ORDER BY s.order_index
                """,
                [*child_params, norm_ref],
            ).fetchall()

            if exact_row is None and not child_rows:
                return {
                    "error_code": "ARTICLE_NOT_FOUND",
                    "message": (
                        f"Article '{norm_ref}' was not found. "
                        "Try searching with search_rules."
                    ),
                    "article_ref": norm_ref,
                    "book": effective_book,
                    **self._traceability(meta, language),
                }

            def _serialize(row: sqlite3.Row) -> dict[str, Any]:
                return {
                    "section_id": row["section_id"],
                    "doc_id": row["doc_id"],
                    "book": row["book"],
                    "chapter": row["chapter"],
                    "article_ref": row["article_ref"],
                    "title": row["title"],
                    "body": row["body"],
                    "category": row["category"],
                    "status": row["status"],
                    "version_date": row["version_date"],
                    "page_start": row["page_start"],
                    "page_end": row["page_end"],
                    "source_url": row["source_url"],
                }

            main_article = (
                _serialize(exact_row) if exact_row is not None else _serialize(child_rows[0])
            )
            link_book = effective_book if effective_book is not None else main_article["book"]
            linked_interpretations, linked_bylaws = self._fetch_linked_items(
                conn, norm_ref, link_book, language
            )

            return {
                "article": main_article,
                "child_sections": [_serialize(r) for r in child_rows],
                "linked_interpretations": linked_interpretations,
                "linked_bylaws": linked_bylaws,
                **self._traceability(meta, language),
            }
        finally:
            conn.close()

    def search_interpretations(
        self,
        query: str | None = None,
        article_ref: str | None = None,
        include_inactive: bool = False,
        language: str = "en",
        limit: int = 8,
    ) -> dict[str, Any]:
        """Search official interpretations by free text and/or target article_ref."""
        try:
            conn = self._connect()
        except FileNotFoundError:
            return self._index_not_ready_error(language)

        try:
            meta = self._load_metadata(conn)
            if not self._is_language_valid(meta, language):
                return self._language_error(meta, language)
            has_query = bool(query and query.strip())
            has_ref = bool(article_ref and article_ref.strip())
            if not has_query and not has_ref:
                return self._invalid_query_error(
                    meta,
                    "At least one of 'query' or 'article_ref' must be provided.",
                    language,
                )
            if limit < 1 or limit > 25:
                return self._invalid_query_error(
                    meta, "Parameter 'limit' must be between 1 and 25.", language
                )

            clauses = ["s.category = 'interpretation'"]
            params: list[Any] = []
            lang_sql, lang_params = self._language_clause(language, "s")
            if lang_sql is not None:
                clauses.append(lang_sql)
                params.extend(lang_params)
            if not include_inactive:
                clauses.append("s.status = 'active'")
            else:
                clauses.append("s.status IN ('active', 'inactive')")

            if has_ref and article_ref is not None:
                parsed_book, norm_ref = parse_book_and_article(article_ref)
                if norm_ref is None:
                    return self._invalid_query_error(
                        meta, f"Invalid article_ref: '{article_ref}'.", language
                    )
                clauses.append(
                    """
                    EXISTS (
                        SELECT 1 FROM cross_references cr
                        WHERE cr.source_section_id = s.section_id
                          AND (cr.target_article_ref = ? OR cr.target_article_ref LIKE ? || '.%')
                          AND (? IS NULL OR cr.target_book IS NULL OR cr.target_book = ?)
                    )
                    """
                )
                params.extend([norm_ref, norm_ref, parsed_book, parsed_book])

            if has_query and query is not None:
                fts_query = _build_fts_match_query(query)
                if fts_query is None:
                    return self._invalid_query_error(
                        meta, "Query has no searchable tokens.", language
                    )
                sql = f"""
                    SELECT s.section_id, s.doc_id, s.language, s.book, s.chapter, s.article_ref,
                           s.title, s.body, s.category, s.status, d.version_date,
                           s.page_start, s.page_end, d.source_url,
                           (-bm25(sections_fts, 0.0, 5.0, 3.0, 1.0)) AS score
                    FROM sections_fts
                    JOIN sections s ON s.section_id = sections_fts.section_id
                    JOIN documents d ON d.doc_id = s.doc_id
                    WHERE sections_fts MATCH ? AND {' AND '.join(clauses)}
                    ORDER BY score DESC
                    LIMIT ?
                """
                rows = conn.execute(sql, [fts_query, *params, limit]).fetchall()
            else:
                sql = f"""
                    SELECT s.section_id, s.doc_id, s.language, s.book, s.chapter, s.article_ref,
                           s.title, s.body, s.category, s.status, d.version_date,
                           s.page_start, s.page_end, d.source_url,
                           1.0 AS score
                    FROM sections s
                    JOIN documents d ON d.doc_id = s.doc_id
                    WHERE {' AND '.join(clauses)}
                    ORDER BY CASE WHEN s.status = 'active' THEN 0 ELSE 1 END,
                             d.version_date DESC, s.order_index
                    LIMIT ?
                """
                rows = conn.execute(sql, [*params, limit]).fetchall()

            results = [
                {
                    "section_id": row["section_id"],
                    "doc_id": row["doc_id"],
                    "language": row["language"],
                    "book": row["book"],
                    "chapter": row["chapter"],
                    "article_ref": row["article_ref"],
                    "title": row["title"],
                    "snippet": _truncate_snippet(row["body"]),
                    "category": row["category"],
                    "status": row["status"],
                    "version_date": row["version_date"],
                    "page_start": row["page_start"],
                    "page_end": row["page_end"],
                    "source_url": row["source_url"],
                    "score": float(row["score"]),
                }
                for row in rows
            ]

            return {
                "query": query,
                "article_ref": article_ref,
                "include_inactive": include_inactive,
                "total": len(results),
                "results": results,
                **self._traceability(meta, language),
            }
        finally:
            conn.close()

    def get_recent_changes(
        self,
        book: str | None = None,
        version_date: str | None = None,
        query: str | None = None,
        language: str = "en",
        limit: int = 10,
    ) -> dict[str, Any]:
        """Return sections exclusively from rulebook_diff documents for the requested version."""
        try:
            conn = self._connect()
        except FileNotFoundError:
            return self._index_not_ready_error(language)

        try:
            meta = self._load_metadata(conn)
            if language not in meta["available_languages"]:
                return self._language_error(meta, language)
            if limit < 1 or limit > 25:
                return self._invalid_query_error(
                    meta, "Parameter 'limit' must be between 1 and 25.", language
                )

            target_version = version_date if version_date is not None else meta["corpus_version"]
            clauses = ["s.category = 'rulebook_diff'", "s.language = ?"]
            params: list[Any] = [language]
            if target_version:
                clauses.append("d.version_date = ?")
                params.append(target_version)
            if book is not None:
                clauses.append("s.book = ?")
                params.append(book)

            if query and query.strip():
                fts_query = _build_fts_match_query(query)
                if fts_query is None:
                    return self._invalid_query_error(
                        meta, "Query has no searchable tokens.", language
                    )
                sql = f"""
                    SELECT s.section_id, s.doc_id, s.book, s.chapter, s.article_ref,
                           s.title, s.body, s.category, s.status, d.version_date,
                           s.page_start, s.page_end, d.source_url,
                           (-bm25(sections_fts, 0.0, 5.0, 3.0, 1.0)) AS score
                    FROM sections_fts
                    JOIN sections s ON s.section_id = sections_fts.section_id
                    JOIN documents d ON d.doc_id = s.doc_id
                    WHERE sections_fts MATCH ? AND {' AND '.join(clauses)}
                    ORDER BY score DESC
                    LIMIT ?
                """
                rows = conn.execute(sql, [fts_query, *params, limit]).fetchall()
            else:
                sql = f"""
                    SELECT s.section_id, s.doc_id, s.book, s.chapter, s.article_ref,
                           s.title, s.body, s.category, s.status, d.version_date,
                           s.page_start, s.page_end, d.source_url,
                           1.0 AS score
                    FROM sections s
                    JOIN documents d ON d.doc_id = s.doc_id
                    WHERE {' AND '.join(clauses)}
                    ORDER BY s.book, s.order_index
                    LIMIT ?
                """
                rows = conn.execute(sql, [*params, limit]).fetchall()

            results = [
                {
                    "section_id": row["section_id"],
                    "doc_id": row["doc_id"],
                    "book": row["book"],
                    "chapter": row["chapter"],
                    "article_ref": row["article_ref"],
                    "title": row["title"],
                    "snippet": _truncate_snippet(row["body"]),
                    "category": row["category"],
                    "status": row["status"],
                    "version_date": row["version_date"],
                    "page_start": row["page_start"],
                    "page_end": row["page_end"],
                    "source_url": row["source_url"],
                    "score": float(row["score"]),
                }
                for row in rows
            ]

            return {
                "version_date": target_version,
                "book": book,
                "total": len(results),
                "results": results,
                **self._traceability(meta, language),
            }
        finally:
            conn.close()

    def list_documents(
        self,
        category: str | None = None,
        status: str | None = "active",
        book: str | None = None,
        language: str = "en",
    ) -> dict[str, Any]:
        """List indexed documents matching optional category, status, book, and language."""
        try:
            conn = self._connect()
        except FileNotFoundError:
            return self._index_not_ready_error(language)

        try:
            meta = self._load_metadata(conn)
            if not self._is_language_valid(meta, language):
                return self._language_error(meta, language)

            clauses: list[str] = []
            params: list[Any] = []
            lang_sql, lang_params = self._language_clause(language, "")
            if lang_sql is not None:
                clauses.append(lang_sql)
                params.extend(lang_params)
            if category is not None:
                clauses.append("category = ?")
                params.append(category)
            if status is not None:
                clauses.append("status = ?")
                params.append(status)
            if book is not None:
                clauses.append("book = ?")
                params.append(book)

            where_sql = " AND ".join(clauses) if clauses else "1=1"
            rows = conn.execute(
                f"""
                SELECT doc_id, title, language, category, status, book,
                       version_date, uploaded_at, parse_status, source_url
                FROM documents
                WHERE {where_sql}
                ORDER BY category, book, version_date DESC, doc_id
                """,
                params,
            ).fetchall()

            documents = [
                {
                    "doc_id": row["doc_id"],
                    "title": row["title"],
                    "language": row["language"],
                    "category": row["category"],
                    "status": row["status"],
                    "book": row["book"],
                    "version_date": row["version_date"],
                    "uploaded_at": row["uploaded_at"],
                    "parse_status": row["parse_status"],
                    "source_url": row["source_url"],
                }
                for row in rows
            ]

            return {
                "total": len(documents),
                "documents": documents,
                **self._traceability(meta, language),
            }
        finally:
            conn.close()
