"""Optional semantic search and Reciprocal Rank Fusion (RRF) helpers."""

from __future__ import annotations

import math
import os
import sqlite3
from collections.abc import Sequence
from typing import Protocol, runtime_checkable


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol for pluggable text embedding providers."""

    dimension: int

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text."""
        ...


def is_semantic_enabled() -> bool:
    """Return True only when WARULES_SEMANTIC=1 and sqlite_vec is importable."""
    if os.getenv("WARULES_SEMANTIC") != "1":
        return False
    try:
        import sqlite_vec  # noqa: F401
    except ImportError:
        return False
    return True


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]],
    k: int = 60,
) -> dict[str, float]:
    """Combine multiple ranked section_id lists using RRF: sum(1 / (k + rank))."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        seen: set[str] = set()
        for rank, item_id in enumerate(ranking, start=1):
            if item_id in seen:
                continue
            seen.add(item_id)
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    return scores


def _cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(vec_a) != len(vec_b) or not vec_a:
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _has_vec_table(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master "
        "WHERE name = 'section_embeddings' AND type IN ('table', 'view')"
    ).fetchone()
    return row is not None


def _search_via_sqlite_vec(
    conn: sqlite3.Connection,
    query_vec: Sequence[float],
    *,
    language: str,
    book: str | None,
    category: str | None,
    status: str | None,
    exclude_categories: Sequence[str],
    limit: int,
) -> list[tuple[str, float]] | None:
    """Query sqlite-vec section_embeddings if available; return None to trigger fallback."""
    if not is_semantic_enabled() or not _has_vec_table(conn):
        return None
    try:
        import sqlite_vec

        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        blob = sqlite_vec.serialize_float32(list(query_vec))
        rows = conn.execute(
            """
            SELECT s.section_id, (1.0 - v.distance) AS similarity,
                   s.language, s.book, s.category, s.status
            FROM section_embeddings v
            JOIN sections s ON s.rowid = v.section_rowid
            WHERE v.embedding MATCH ? AND k = ?
            """,
            (blob, max(limit * 4, 40)),
        ).fetchall()
    except Exception:
        return None

    excluded = set(exclude_categories)
    filtered: list[tuple[str, float]] = []
    for section_id, similarity, sec_lang, sec_book, sec_cat, sec_status in rows:
        if language != "all" and sec_lang != language:
            continue
        if book is not None and sec_book != book:
            continue
        if category is not None and sec_cat != category:
            continue
        if status is not None and sec_status != status:
            continue
        if sec_cat in excluded:
            continue
        filtered.append((section_id, float(similarity)))
    filtered.sort(key=lambda item: item[1], reverse=True)
    return filtered[:limit]


def semantic_search_sections(
    conn: sqlite3.Connection,
    query: str,
    provider: EmbeddingProvider | None = None,
    *,
    language: str = "en",
    book: str | None = None,
    category: str | None = None,
    status: str | None = "active",
    exclude_categories: Sequence[str] = (),
    limit: int = 20,
) -> list[tuple[str, float]]:
    """Run optional semantic vector search over sections, degrading gracefully to []."""
    if os.getenv("WARULES_SEMANTIC") != "1" or provider is None or not query.strip():
        return []

    query_vecs = provider.embed([query])
    if not query_vecs:
        return []
    query_vec = query_vecs[0]

    vec_hits = _search_via_sqlite_vec(
        conn,
        query_vec,
        language=language,
        book=book,
        category=category,
        status=status,
        exclude_categories=exclude_categories,
        limit=limit,
    )
    if vec_hits is not None:
        return vec_hits

    clauses: list[str] = []
    params: list[object] = []
    if language != "all":
        clauses.append("language = ?")
        params.append(language)
    if book is not None:
        clauses.append("book = ?")
        params.append(book)
    if category is not None:
        clauses.append("category = ?")
        params.append(category)
    if status is not None:
        clauses.append("status = ?")
        params.append(status)
    if exclude_categories:
        placeholders = ", ".join("?" for _ in exclude_categories)
        clauses.append(f"category NOT IN ({placeholders})")
        params.extend(exclude_categories)

    where_sql = " AND ".join(clauses) if clauses else "1=1"
    rows = conn.execute(
        f"SELECT section_id, article_ref, title, body FROM sections WHERE {where_sql}",
        params,
    ).fetchall()
    if not rows:
        return []

    texts = [
        f"{article_ref or ''} {title}\n{body}".strip()
        for _, article_ref, title, body in rows
    ]
    doc_vecs = provider.embed(texts)
    scored: list[tuple[str, float]] = []
    for (section_id, _, _, _), doc_vec in zip(rows, doc_vecs, strict=False):
        sim = _cosine_similarity(query_vec, doc_vec)
        if sim > 0.0:
            scored.append((section_id, sim))
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:limit]
