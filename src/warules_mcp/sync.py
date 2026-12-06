"""End-to-end incremental sync orchestration from World Archery extranet to SQLite index."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pymupdf
from pydantic import BaseModel

from warules_mcp.classifier import ClassifiedDocument, classify_discovered_documents
from warules_mcp.crawler import DEFAULT_BASE_URL, DEFAULT_ROOT_DIR_ID, crawl_extranet
from warules_mcp.index_builder import build_index
from warules_mcp.models import (
    DocumentCategory,
    Manifest,
    ManifestEntry,
    ParsedDocument,
    ParsedSection,
    ParseStatus,
)
from warules_mcp.pdf_parser import parse_pdf_file
from warules_mcp.rfeta_crawler import (
    crawl_rfeta_interpretations,
    crawl_rfeta_regulations,
    extract_rfeta_concept,
)
from warules_mcp.storage import (
    load_manifest,
    load_parsed_document,
    save_manifest,
    save_parsed_document,
)


class SyncSummary(BaseModel):
    """Summary statistics produced by an incremental or full sync run."""

    corpus_version: str | None
    total_discovered: int
    processed_count: int
    downloaded_count: int
    skipped_count: int
    unsupported_count: int
    error_count: int
    manifest_path: str
    db_path: str


def _should_include(
    item: ClassifiedDocument,
    corpus_version: str | None,
    latest_only: bool,
) -> bool:
    """Determine whether a classified document should be synced under latest_only rules."""
    if not latest_only:
        return True
    if item.category == "rulebook" and item.status == "historical":
        return False
    return not (
        item.category == "rulebook_diff"
        and corpus_version is not None
        and item.version_date is not None
        and item.version_date != corpus_version
    )


def _make_manifest_entry(
    item: ClassifiedDocument,
    *,
    sha256: str | None,
    parsed_path: str | None,
    parse_status: ParseStatus,
    section_count: int,
) -> ManifestEntry:
    """Build a ManifestEntry from a ClassifiedDocument and parse result metadata."""
    disc = item.discovered
    return ManifestEntry(
        doc_id=disc.doc_id,
        title=disc.title,
        language=item.language,
        category=item.category,
        status=item.status,
        book=item.book,
        version_date=item.version_date,
        period=item.period,
        uploaded_at=disc.uploaded_at,
        source_url=disc.source_url,
        file_ext=disc.file_ext,
        sha256=sha256,
        parsed_path=parsed_path,
        parse_status=parse_status,
        section_count=section_count,
    )


def _enrich_rfeta_title(
    doc_id: str,
    raw_title: str,
    sections: list[ParsedSection],
    *,
    category: DocumentCategory = "interpretation",
    raw_path: Path | None = None,
) -> str:
    """Enrich bare RFETA interpretation codes like '24 FEB 01' with their Concepto."""
    if (
        category != "interpretation"
        or not doc_id.startswith("rfeta-")
        or " - " in raw_title
        or " — " in raw_title
    ):
        return raw_title

    sample_text = ""
    if raw_path is not None and raw_path.exists():
        try:
            with pymupdf.open(raw_path) as pdf_doc:
                if pdf_doc.page_count > 0:
                    sample_text = str(pdf_doc[0].get_text("text"))
        except Exception:
            sample_text = ""
    if not sample_text:
        sample_text = "\n".join(f"{sec.title}\n{sec.body}" for sec in sections[:2])

    concept = extract_rfeta_concept(sample_text)
    if not concept or "|" in concept:
        return raw_title
    enriched = f"{raw_title} — {concept}"
    if sections and sections[0].title == raw_title:
        sections[0].title = enriched
    return enriched


async def _sync_with_client(
    http_client: httpx.AsyncClient,
    *,
    data_dir: Path,
    latest_only: bool,
    force: bool,
    include_rfeta_es: bool,
    root_dir_id: str,
    base_url: str,
) -> SyncSummary:
    """Execute the sync workflow using an already-open httpx.AsyncClient."""
    raw_root = data_dir / "raw"
    parsed_root = data_dir / "parsed"
    index_root = data_dir / "index"
    raw_root.mkdir(parents=True, exist_ok=True)
    parsed_root.mkdir(parents=True, exist_ok=True)
    index_root.mkdir(parents=True, exist_ok=True)

    manifest_path = data_dir / "manifest.json"
    prev_by_doc_id: dict[str, ManifestEntry] = {}
    prev_by_url: dict[str, ManifestEntry] = {}
    if manifest_path.exists():
        prev_manifest = load_manifest(manifest_path)
        prev_by_doc_id = {entry.doc_id: entry for entry in prev_manifest.documents}
        prev_by_url = {entry.source_url: entry for entry in prev_manifest.documents}

    crawl = await crawl_extranet(
        root_dir_id=root_dir_id,
        base_url=base_url,
        client=http_client,
    )
    corpus_version, classified = classify_discovered_documents(crawl.documents)

    included = [
        item for item in classified if _should_include(item, corpus_version, latest_only)
    ]
    rfeta_items: list[ClassifiedDocument] = []
    if include_rfeta_es:
        seen_rfeta_ids: set[str] = set()
        for rfeta_doc in (
            *(await crawl_rfeta_interpretations(client=http_client)),
            *(await crawl_rfeta_regulations(client=http_client)),
        ):
            if rfeta_doc.discovered.doc_id not in seen_rfeta_ids:
                seen_rfeta_ids.add(rfeta_doc.discovered.doc_id)
                rfeta_items.append(rfeta_doc)
    included.extend(rfeta_items)
    total_discovered = len(crawl.documents) + len(rfeta_items)

    entries: list[ManifestEntry] = []
    downloaded_count = 0
    skipped_count = 0
    unsupported_count = 0
    error_count = 0

    for item in included:
        disc = item.discovered
        prev_entry = prev_by_doc_id.get(disc.doc_id) or prev_by_url.get(disc.source_url)

        if item.parse_status == "unsupported_format":
            unsupported_count += 1
            entries.append(
                _make_manifest_entry(
                    item,
                    sha256=None,
                    parsed_path=None,
                    parse_status="unsupported_format",
                    section_count=0,
                )
            )
            continue

        if (
            not force
            and prev_entry is not None
            and (prev_entry.uploaded_at, prev_entry.status, prev_entry.version_date)
            == (disc.uploaded_at, item.status, item.version_date)
            and prev_entry.parsed_path is not None
            and (parsed_root / prev_entry.parsed_path).exists()
        ):
            skipped_count += 1
            entries.append(prev_entry)
            continue

        try:
            response = await http_client.get(disc.source_url)
            response.raise_for_status()
            content = response.content
        except httpx.HTTPError:
            error_count += 1
            entries.append(
                _make_manifest_entry(
                    item,
                    sha256=None,
                    parsed_path=None,
                    parse_status="error",
                    section_count=0,
                )
            )
            continue

        file_ext = disc.file_ext or "pdf"
        raw_path = raw_root / f"{disc.doc_id}.{file_ext}"
        raw_path.write_bytes(content)
        downloaded_count += 1
        sha256 = hashlib.sha256(content).hexdigest()

        if (
            not force
            and prev_entry is not None
            and prev_entry.sha256 == sha256
            and prev_entry.status == item.status
            and prev_entry.parsed_path is not None
            and (parsed_root / prev_entry.parsed_path).exists()
        ):
            entries.append(
                ManifestEntry(
                    doc_id=disc.doc_id,
                    title=prev_entry.title,
                    language=item.language,
                    category=item.category,
                    status=item.status,
                    book=item.book,
                    version_date=item.version_date,
                    period=item.period,
                    uploaded_at=disc.uploaded_at,
                    source_url=disc.source_url,
                    file_ext=disc.file_ext,
                    sha256=sha256,
                    parsed_path=prev_entry.parsed_path,
                    parse_status=prev_entry.parse_status,
                    section_count=prev_entry.section_count,
                )
            )
            continue

        parse_result = parse_pdf_file(
            pdf_path=raw_path,
            doc_id=disc.doc_id,
            title=disc.title,
            language=item.language,
            category=item.category,
            status=item.status,
            book=item.book,
        )

        if parse_result.parse_status == "error":
            error_count += 1
            entries.append(
                _make_manifest_entry(
                    item,
                    sha256=sha256,
                    parsed_path=None,
                    parse_status="error",
                    section_count=0,
                )
            )
            continue

        resolved_title = _enrich_rfeta_title(
            disc.doc_id,
            disc.title,
            parse_result.sections,
            category=item.category,
            raw_path=raw_path,
        )
        parsed_doc = ParsedDocument(
            doc_id=disc.doc_id,
            title=resolved_title,
            language=item.language,
            category=item.category,
            status=item.status,
            book=item.book,
            version_date=item.version_date,
            period=item.period,
            uploaded_at=disc.uploaded_at,
            source_dir_id=disc.source_dir_id,
            source_path=disc.source_path,
            source_url=disc.source_url,
            file_ext=disc.file_ext,
            sha256=sha256,
            parse_status=parse_result.parse_status,
            parse_error=parse_result.parse_error,
            page_count=parse_result.page_count,
            sections=parse_result.sections,
        )
        relpath = save_parsed_document(parsed_doc, parsed_root)
        entries.append(
            ManifestEntry(
                doc_id=disc.doc_id,
                title=resolved_title,
                language=item.language,
                category=item.category,
                status=item.status,
                book=item.book,
                version_date=item.version_date,
                period=item.period,
                uploaded_at=disc.uploaded_at,
                source_url=disc.source_url,
                file_ext=disc.file_ext,
                sha256=sha256,
                parsed_path=relpath,
                parse_status=parse_result.parse_status,
                section_count=len(parse_result.sections),
            )
        )

    available_languages = sorted({entry.language for entry in entries}) or ["en"]
    detected_upstream = sorted(
        {*crawl.detected_languages_upstream, *(["es"] if rfeta_items else [])}
    )
    manifest = Manifest(
        source_root_url=f"{base_url}?dir={root_dir_id}",
        corpus_version=corpus_version,
        latest_rulebook_version=corpus_version,
        default_language="en",
        available_languages=available_languages,
        detected_languages_upstream=detected_upstream,
        last_synced_at=datetime.now(UTC).isoformat(),
        documents=entries,
    )
    save_manifest(manifest, manifest_path)
    db_path = build_index(data_dir)

    return SyncSummary(
        corpus_version=corpus_version,
        total_discovered=total_discovered,
        processed_count=len(included),
        downloaded_count=downloaded_count,
        skipped_count=skipped_count,
        unsupported_count=unsupported_count,
        error_count=error_count,
        manifest_path=str(manifest_path),
        db_path=str(db_path),
    )


def reparse_local(data_dir: Path) -> dict[str, object]:
    """Re-parse all locally cached PDFs under data/raw/ and rebuild SQLite index."""
    data_dir = Path(data_dir)
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    raw_root = data_dir / "raw"
    parsed_root = data_dir / "parsed"
    parsed_root.mkdir(parents=True, exist_ok=True)

    manifest = load_manifest(manifest_path)
    latest_bylaw_period = max(
        (e.period for e in manifest.documents if e.category == "bylaw" and e.period),
        default=None,
    )
    updated_entries: list[ManifestEntry] = []
    reparsed_count = 0
    missing_raw_count = 0
    error_count = 0

    for entry in manifest.documents:
        resolved_status = entry.status
        title_lower = entry.title.lower()
        if entry.category == "interpretation" and (
            "inactive" in title_lower or "no longer in effect" in title_lower
        ):
            resolved_status = "inactive"
        elif (
            entry.category == "bylaw"
            and latest_bylaw_period is not None
            and entry.period is not None
            and entry.period < latest_bylaw_period
        ):
            resolved_status = "historical"

        if entry.parse_status not in {"parsed", "scanned_no_text"}:
            updated_entries.append(entry.model_copy(update={"status": resolved_status}))
            continue

        file_ext = entry.file_ext or "pdf"
        raw_path = raw_root / f"{entry.doc_id}.{file_ext}"
        if not raw_path.exists():
            missing_raw_count += 1
            updated_entries.append(entry.model_copy(update={"status": resolved_status}))
            continue

        source_dir_id = ""
        source_path = ""
        if entry.parsed_path:
            existing_json = parsed_root / entry.parsed_path
            if existing_json.exists():
                prev_doc = load_parsed_document(existing_json)
                source_dir_id = prev_doc.source_dir_id
                source_path = prev_doc.source_path

        parse_result = parse_pdf_file(
            pdf_path=raw_path,
            doc_id=entry.doc_id,
            title=entry.title,
            language=entry.language,
            category=entry.category,
            status=resolved_status,
            book=entry.book,
        )
        if parse_result.parse_status == "error":
            error_count += 1
            updated_entries.append(entry.model_copy(update={"status": resolved_status}))
            continue

        resolved_title = _enrich_rfeta_title(
            entry.doc_id,
            entry.title,
            parse_result.sections,
            category=entry.category,
            raw_path=raw_path,
        )
        parsed_doc = ParsedDocument(
            doc_id=entry.doc_id,
            title=resolved_title,
            language=entry.language,
            category=entry.category,
            status=resolved_status,
            book=entry.book,
            version_date=entry.version_date,
            period=entry.period,
            uploaded_at=entry.uploaded_at,
            source_dir_id=source_dir_id,
            source_path=source_path,
            source_url=entry.source_url,
            file_ext=entry.file_ext,
            sha256=entry.sha256,
            parse_status=parse_result.parse_status,
            parse_error=parse_result.parse_error,
            page_count=parse_result.page_count,
            sections=parse_result.sections,
        )
        relpath = save_parsed_document(parsed_doc, parsed_root)
        reparsed_count += 1
        updated_entries.append(
            ManifestEntry(
                doc_id=entry.doc_id,
                title=resolved_title,
                language=entry.language,
                category=entry.category,
                status=resolved_status,
                book=entry.book,
                version_date=entry.version_date,
                period=entry.period,
                uploaded_at=entry.uploaded_at,
                source_url=entry.source_url,
                file_ext=entry.file_ext,
                sha256=entry.sha256,
                parsed_path=relpath,
                parse_status=parse_result.parse_status,
                section_count=len(parse_result.sections),
            )
        )

    manifest.documents = updated_entries
    manifest.available_languages = sorted({e.language for e in updated_entries}) or ["en"]
    save_manifest(manifest, manifest_path)
    db_path = build_index(data_dir)
    return {
        "corpus_version": manifest.corpus_version,
        "total_documents": len(updated_entries),
        "reparsed_count": reparsed_count,
        "missing_raw_count": missing_raw_count,
        "error_count": error_count,
        "manifest_path": str(manifest_path),
        "db_path": str(db_path),
    }


async def sync_rules(
    data_dir: Path,
    latest_only: bool = True,
    force: bool = False,
    include_rfeta_es: bool = False,
    root_dir_id: str = DEFAULT_ROOT_DIR_ID,
    base_url: str = DEFAULT_BASE_URL,
    client: httpx.AsyncClient | None = None,
) -> SyncSummary:
    """Crawl, download, parse, persist manifest, and rebuild SQLite index."""
    data_dir = Path(data_dir)
    if client is not None:
        return await _sync_with_client(
            client,
            data_dir=data_dir,
            latest_only=latest_only,
            force=force,
            include_rfeta_es=include_rfeta_es,
            root_dir_id=root_dir_id,
            base_url=base_url,
        )

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=30.0,
        headers={"User-Agent": "Mozilla/5.0 (compatible; warules-mcp/0.1)"},
    ) as owned_client:
        return await _sync_with_client(
            owned_client,
            data_dir=data_dir,
            latest_only=latest_only,
            force=force,
            include_rfeta_es=include_rfeta_es,
            root_dir_id=root_dir_id,
            base_url=base_url,
        )
