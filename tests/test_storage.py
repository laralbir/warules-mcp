"""Tests for deterministic JSON storage and manifest persistence."""

import hashlib
import json
from pathlib import Path

from warules_mcp.models import Manifest, ManifestEntry, ParsedDocument, ParsedSection
from warules_mcp.storage import (
    compute_manifest_hash,
    load_all_parsed_documents,
    load_manifest,
    load_parsed_document,
    parsed_document_relpath,
    save_manifest,
    save_parsed_document,
    slugify,
)


def _sample_doc(doc_id: str = "extranet-100", book: str = "3") -> ParsedDocument:
    return ParsedDocument(
        doc_id=doc_id,
        title=f"EN-Book {book} - 2026-08-15 Version",
        language="en",
        category="rulebook",
        status="active",
        book=book,
        version_date="2026-08-15",
        source_dir_id="1419",
        source_path="Rules/Rule_Book_versions/2026-08-15/EN",
        source_url=f"https://documents.worldarchery.sport/{doc_id}.pdf",
        file_ext="pdf",
        sha256="deadbeef",
        page_count=2,
        sections=[
            ParsedSection(
                section_id=f"{doc_id}#11.1.2",
                doc_id=doc_id,
                language="en",
                category="rulebook",
                status="active",
                book=book,
                chapter="Chapter 11",
                article_ref="11.1.2",
                title="Barebow Division",
                body="Bow must pass through a 12.2 cm ring.",
                page_start=1,
                page_end=2,
                order_index=1,
            ),
            ParsedSection(
                section_id=f"{doc_id}#0000",
                doc_id=doc_id,
                language="en",
                category="rulebook",
                status="active",
                book=book,
                title="Front Matter",
                body="Intro",
                page_start=1,
                page_end=1,
                order_index=0,
            ),
        ],
    )


def test_parsed_document_deterministic_json_roundtrip(tmp_data_dirs: dict[str, Path]) -> None:
    parsed_root = tmp_data_dirs["parsed"]
    doc = _sample_doc()

    relpath = save_parsed_document(doc, parsed_root)
    assert relpath == parsed_document_relpath(doc)
    full_path = parsed_root / relpath
    raw_first = full_path.read_bytes()
    hash_first = hashlib.sha256(raw_first).hexdigest()

    # Ends with trailing newline and keys sorted
    text = raw_first.decode("utf-8")
    assert text.endswith("\n")
    parsed_json = json.loads(text)
    assert list(parsed_json.keys()) == sorted(parsed_json.keys())
    # Sections sorted deterministically by order_index
    assert [s["order_index"] for s in parsed_json["sections"]] == [0, 1]

    # Writing again produces byte-for-byte identical output
    save_parsed_document(doc, parsed_root)
    raw_second = full_path.read_bytes()
    assert hashlib.sha256(raw_second).hexdigest() == hash_first

    loaded = load_parsed_document(full_path)
    assert loaded.doc_id == doc.doc_id
    assert [s.order_index for s in loaded.sections] == [0, 1]


def test_manifest_sorts_entries_and_hashes_deterministically(
    tmp_data_dirs: dict[str, Path],
) -> None:
    manifest_path = tmp_data_dirs["manifest"]
    e2 = ManifestEntry(
        doc_id="extranet-200",
        title="Doc B",
        language="en",
        category="interpretation",
        status="active",
        source_url="https://example.com/b.pdf",
        file_ext="pdf",
        parse_status="parsed",
    )
    e1 = ManifestEntry(
        doc_id="extranet-050",
        title="Doc A",
        language="en",
        category="rulebook",
        status="active",
        book="5.1",
        version_date="2026-08-15",
        source_url="https://example.com/a.pdf",
        file_ext="pdf",
        parse_status="parsed",
    )
    manifest = Manifest(
        corpus_version="2026-08-15",
        latest_rulebook_version="2026-08-15",
        documents=[e2, e1],
    )
    save_manifest(manifest, manifest_path)
    hash1 = compute_manifest_hash(manifest_path)

    loaded = load_manifest(manifest_path)
    assert [d.doc_id for d in loaded.documents] == ["extranet-050", "extranet-200"]
    assert loaded.corpus_version == "2026-08-15"

    # Re-saving unsorted produces identical hash
    save_manifest(manifest, manifest_path)
    assert compute_manifest_hash(manifest_path) == hash1


def test_load_all_parsed_documents_and_slugify(tmp_data_dirs: dict[str, Path]) -> None:
    assert slugify("Kinesio_tape.pdf.pdf") == "kinesio-tape"
    assert slugify("EN-Book_5.1_-_2026-08-15") == "en-book-5-1-2026-08-15"

    parsed_root = tmp_data_dirs["parsed"]
    doc1 = _sample_doc("extranet-10", "1")
    doc2 = _sample_doc("extranet-20", "5.1")
    save_parsed_document(doc1, parsed_root)
    save_parsed_document(doc2, parsed_root)

    docs = load_all_parsed_documents(parsed_root)
    assert [d.doc_id for d in docs] == ["extranet-10", "extranet-20"]


def test_parsed_document_relpath_caps_very_long_titles() -> None:
    long_title = "18 DEC 02 — " + ("DERECHO DEL JUEZ PARA PEDIR DESMONTAJE DE EQUIPO " * 8)
    doc = _sample_doc("rfeta-918", "3").model_copy(
        update={
            "doc_id": "rfeta-918",
            "title": long_title,
            "language": "es",
            "category": "interpretation",
            "version_date": "2019-12-17",
        }
    )
    relpath = parsed_document_relpath(doc)
    filename = Path(relpath).name
    assert relpath.startswith("es/interpretation/")
    assert filename.endswith("-2019-12-17.json")
    assert len(filename.encode("utf-8")) < 180
