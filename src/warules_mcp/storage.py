"""Deterministic JSON persistence for parsed documents and manifest.json."""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from warules_mcp.models import Manifest, ParsedDocument

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def slugify(value: str) -> str:
    """Convert a filename or title into a clean ASCII lowercase slug."""
    cleaned = re.sub(r"(?:\.pdf)+$", "", value.strip(), flags=re.IGNORECASE)
    slug = _NON_ALNUM_RE.sub("-", cleaned.lower()).strip("-")
    return slug or "document"


def dump_deterministic_json(payload: dict[str, Any]) -> str:
    """Serialize a dictionary deterministically for clean Git diffs."""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


_MAX_BASE_SLUG_LEN = 120


def parsed_document_relpath(doc: ParsedDocument) -> str:
    """Return canonical path relative to data/parsed/."""
    base_slug = slugify(doc.title)
    if len(base_slug) > _MAX_BASE_SLUG_LEN:
        trimmed = base_slug[:_MAX_BASE_SLUG_LEN]
        base_slug = trimmed.rsplit("-", 1)[0] or trimmed
    if doc.version_date and doc.version_date not in base_slug:
        filename = f"{base_slug}-{doc.version_date}.json"
    elif doc.doc_id and slugify(doc.doc_id) not in base_slug:
        filename = f"{base_slug}-{slugify(doc.doc_id)}.json"
    else:
        filename = f"{base_slug}.json"
    return f"{doc.language}/{doc.category}/{filename}"


def save_parsed_document(doc: ParsedDocument, parsed_root: Path) -> str:
    """Persist a ParsedDocument deterministically under parsed_root and return its relpath."""
    ordered_sections = sorted(doc.sections, key=lambda s: s.order_index)
    canonical = doc.model_copy(update={"sections": ordered_sections})
    relpath = parsed_document_relpath(canonical)
    target = parsed_root / relpath
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        dump_deterministic_json(canonical.model_dump(mode="json")),
        encoding="utf-8",
    )
    return relpath


def load_parsed_document(path: Path) -> ParsedDocument:
    """Load a ParsedDocument from JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return ParsedDocument.model_validate(data)


def load_all_parsed_documents(parsed_root: Path) -> list[ParsedDocument]:
    """Load all ParsedDocument files sorted deterministically by doc_id."""
    if not parsed_root.exists():
        return []
    docs = [load_parsed_document(p) for p in sorted(parsed_root.rglob("*.json"))]
    docs.sort(key=lambda d: d.doc_id)
    return docs


def save_manifest(manifest: Manifest, manifest_path: Path) -> None:
    """Persist Manifest deterministically with entries sorted by doc_id."""
    ordered_entries = sorted(manifest.documents, key=lambda e: e.doc_id)
    canonical = manifest.model_copy(
        update={
            "documents": ordered_entries,
            "available_languages": sorted(set(manifest.available_languages)),
            "detected_languages_upstream": sorted(set(manifest.detected_languages_upstream)),
        }
    )
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        dump_deterministic_json(canonical.model_dump(mode="json")),
        encoding="utf-8",
    )


def load_manifest(manifest_path: Path) -> Manifest:
    """Load Manifest from manifest_path."""
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    return Manifest.model_validate(data)


def compute_manifest_hash(manifest_path: Path) -> str:
    """Return SHA-256 hex digest of manifest.json contents."""
    return hashlib.sha256(manifest_path.read_bytes()).hexdigest()
