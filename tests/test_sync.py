"""Tests for end-to-end incremental sync orchestration (T07)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import httpx
import pymupdf
import pytest
import respx

from warules_mcp.storage import load_manifest
from warules_mcp.sync import SyncSummary, reparse_local, sync_rules

BASE_URL = "https://extranet.worldarchery.sport/documents/"


def _folder_row(ref: str, name: str) -> str:
    return (
        f'<tr type="folder" ref="{ref}" fldName="{name}">'
        f'<td><a class="filename" href="?dir={ref}">{name}</a></td>'
        f"</tr>"
    )


def _doc_row(
    ref: str,
    filename: str,
    url: str,
    uploaded_at: str | None = None,
) -> str:
    uploaded = f" <span>[Uploaded: {uploaded_at}]</span>" if uploaded_at else ""
    return (
        f'<tr ref="{ref}" type="document" fileName="{filename}">'
        f'<td><a class="filename" href="{url}">{filename}</a>{uploaded}</td>'
        f"</tr>"
    )


def _wrap_table(*rows: str) -> str:
    return f"<html><body><table>{''.join(rows)}</table></body></html>"


def _make_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    for idx, line in enumerate(lines):
        page.insert_text((50, 60 + idx * 24), line)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_scanned_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 200, 200), color=(0, 0, 0), fill=(0.5, 0.5, 0.5))
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_extranet_fixture(book3_uploaded: str = "2026-08-15 10:00") -> dict[str, str]:
    return {
        "47": _wrap_table(
            _folder_row("761", "Rule_Book_versions"),
            _folder_row("48", "Interpretations"),
            _folder_row("60", "French"),
            _doc_row(
                "5001",
                "Form1.doc",
                "https://documents.worldarchery.sport/Forms/Form1.doc",
                "2023-05-01 08:00",
            ),
        ),
        "761": _wrap_table(
            _folder_row("762", "2026-08-15"),
            _folder_row("763", "2024-01-15"),
        ),
        "762": _wrap_table(_folder_row("764", "EN")),
        "764": _wrap_table(
            _doc_row(
                "6021",
                "EN-Book_3_-_2026-08_15_Version.pdf",
                "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/EN/EN-Book_3_-_2026-08_15_Version.pdf",
                book3_uploaded,
            )
        ),
        "763": _wrap_table(_folder_row("766", "EN")),
        "766": _wrap_table(
            _doc_row(
                "5501",
                "EN-Book_1_-_2024-01-15_Version.pdf",
                "https://documents.worldarchery.sport/Rule_Book_versions/2024-01-15/EN/EN-Book_1_-_2024-01-15_Version.pdf",
                "2024-01-15 09:00",
            )
        ),
        "48": _wrap_table(_folder_row("61", "English")),
        "61": _wrap_table(
            _doc_row(
                "6102",
                "2025 - 21 Octobre - Barebow Weights.pdf",
                "https://documents.worldarchery.sport/Interpretations/2025-10-21_Barebow.pdf",
                "2025-10-21 14:30",
            )
        ),
    }


@pytest.mark.asyncio
async def test_sync_first_run_incremental_skip_and_force_history(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"

    book3_url = "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/EN/EN-Book_3_-_2026-08_15_Version.pdf"
    book1_url = "https://documents.worldarchery.sport/Rule_Book_versions/2024-01-15/EN/EN-Book_1_-_2024-01-15_Version.pdf"
    interp_url = "https://documents.worldarchery.sport/Interpretations/2025-10-21_Barebow.pdf"
    form_url = "https://documents.worldarchery.sport/Forms/Form1.doc"

    book3_pdf = _make_pdf_bytes(
        [
            "Chapter 11 Barebow",
            "11.4.2.1 Barebow Arrow Rest and Weights",
            "Weights may be attached to the lower part of the riser.",
        ]
    )
    book1_pdf = _make_pdf_bytes(
        [
            "Chapter 1 Constitution",
            "1.1 General Provisions",
            "Historical Book 1 rules from 2024.",
        ]
    )
    interp_pdf = _make_pdf_bytes(
        [
            "Interpretation: Barebow Integrated Weights",
            "Regarding Book 3, Art. 11.4.2.1, integrated damper weights are allowed.",
        ]
    )

    pages = _build_extranet_fixture()

    with respx.mock(assert_all_called=False) as mock:
        for dir_id, html in pages.items():
            mock.get(f"{BASE_URL}?dir={dir_id}").mock(return_value=httpx.Response(200, text=html))

        book3_route = mock.get(book3_url).mock(
            return_value=httpx.Response(200, content=book3_pdf)
        )
        book1_route = mock.get(book1_url).mock(
            return_value=httpx.Response(200, content=book1_pdf)
        )
        interp_route = mock.get(interp_url).mock(
            return_value=httpx.Response(200, content=interp_pdf)
        )
        form_route = mock.get(form_url).mock(
            return_value=httpx.Response(200, content=b"binary-doc")
        )

        # 1. First sync with latest_only=True
        summary1 = await sync_rules(data_dir=data_dir, latest_only=True, force=False)

        assert isinstance(summary1, SyncSummary)
        assert summary1.corpus_version == "2026-08-15"
        assert summary1.total_discovered == 4
        assert summary1.processed_count == 3
        assert summary1.downloaded_count == 2
        assert summary1.skipped_count == 0
        assert summary1.unsupported_count == 1
        assert summary1.error_count == 0
        assert Path(summary1.manifest_path) == data_dir / "manifest.json"
        assert Path(summary1.db_path) == data_dir / "index" / "warules.db"

        assert book3_route.call_count == 1
        assert interp_route.call_count == 1
        assert book1_route.call_count == 0
        assert form_route.call_count == 0

        manifest1 = load_manifest(data_dir / "manifest.json")
        assert manifest1.corpus_version == "2026-08-15"
        assert manifest1.latest_rulebook_version == "2026-08-15"
        assert manifest1.available_languages == ["en"]
        assert manifest1.detected_languages_upstream == ["en", "fr"]
        assert manifest1.last_synced_at is not None

        entries_by_id = {e.doc_id: e for e in manifest1.documents}
        assert set(entries_by_id.keys()) == {"extranet-5001", "extranet-6021", "extranet-6102"}
        assert entries_by_id["extranet-5001"].parse_status == "unsupported_format"
        assert entries_by_id["extranet-5001"].category == "form"
        assert entries_by_id["extranet-6021"].parse_status == "parsed"
        assert entries_by_id["extranet-6021"].status == "active"
        assert entries_by_id["extranet-6102"].parse_status == "parsed"

        # Verify SQLite index contents
        conn = sqlite3.connect(summary1.db_path)
        try:
            doc_ids = {
                row[0] for row in conn.execute("SELECT doc_id FROM documents").fetchall()
            }
            assert doc_ids == {"extranet-5001", "extranet-6021", "extranet-6102"}
            refs = conn.execute(
                "SELECT target_book, target_article_ref FROM cross_references"
            ).fetchall()
            assert ("3", "11.4.2.1") in refs
        finally:
            conn.close()

        # 2. Second identical sync (force=False): must skip PDF downloads
        summary2 = await sync_rules(data_dir=data_dir, latest_only=True, force=False)
        assert summary2.corpus_version == "2026-08-15"
        assert summary2.total_discovered == 4
        assert summary2.downloaded_count == 0
        assert summary2.skipped_count == 2
        assert summary2.unsupported_count == 1
        assert summary2.error_count == 0
        assert book3_route.call_count == 1
        assert interp_route.call_count == 1
        assert form_route.call_count == 0

        # 3. Sync with force=True and latest_only=False: re-downloads and includes Book 1
        async with httpx.AsyncClient() as client:
            summary3 = await sync_rules(
                data_dir=data_dir,
                latest_only=False,
                force=True,
                client=client,
            )

        assert summary3.corpus_version == "2026-08-15"
        assert summary3.total_discovered == 4
        assert summary3.processed_count == 4
        assert summary3.downloaded_count == 3
        assert summary3.skipped_count == 0
        assert summary3.unsupported_count == 1
        assert summary3.error_count == 0
        assert book3_route.call_count == 2
        assert interp_route.call_count == 2
        assert book1_route.call_count == 1
        assert form_route.call_count == 0

        manifest3 = load_manifest(data_dir / "manifest.json")
        entries3 = {e.doc_id: e for e in manifest3.documents}
        assert "extranet-5501" in entries3
        assert entries3["extranet-5501"].status == "historical"
        assert entries3["extranet-5501"].category == "rulebook"
        assert (data_dir / "raw" / "extranet-5501.pdf").exists()


@pytest.mark.asyncio
async def test_sync_reuses_parsed_json_when_sha256_matches_and_excludes_historical_diff(
    tmp_data_dirs: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"

    book3_url = "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/EN/EN-Book_3_-_2026-08_15_Version.pdf"
    diff_old_url = "https://documents.worldarchery.sport/Rule_Book_versions/2024-01-15/EN/EN-Book_1_-_Differences_2024-01-15_Version.pdf"
    diff_new_url = "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/EN/EN-Book_3_-_Differences_2026-08-15_Version.pdf"

    pdf_bytes = _make_pdf_bytes(
        [
            "Chapter 11 Barebow",
            "11.1 Bows",
            "Standard barebow requirements.",
        ]
    )

    def make_pages(uploaded_at: str) -> dict[str, str]:
        return {
            "47": _wrap_table(_folder_row("761", "Rule_Book_versions")),
            "761": _wrap_table(
                _folder_row("762", "2026-08-15"),
                _folder_row("763", "2024-01-15"),
            ),
            "762": _wrap_table(_folder_row("764", "EN")),
            "764": _wrap_table(
                _doc_row(
                    "6021",
                    "EN-Book_3_-_2026-08_15_Version.pdf",
                    book3_url,
                    uploaded_at,
                ),
                _doc_row(
                    "6022",
                    "EN-Book_3_-_Differences_2026-08-15_Version.pdf",
                    diff_new_url,
                    "2026-08-15 10:05",
                ),
            ),
            "763": _wrap_table(_folder_row("766", "EN")),
            "766": _wrap_table(
                _doc_row(
                    "5502",
                    "EN-Book_1_-_Differences_2024-01-15_Version.pdf",
                    diff_old_url,
                    "2024-01-15 09:05",
                )
            ),
        }

    with respx.mock(assert_all_called=False) as mock:
        for dir_id, html in make_pages("2026-08-15 10:00").items():
            mock.get(f"{BASE_URL}?dir={dir_id}").mock(return_value=httpx.Response(200, text=html))
        mock.get(book3_url).mock(return_value=httpx.Response(200, content=pdf_bytes))
        mock.get(diff_new_url).mock(return_value=httpx.Response(200, content=pdf_bytes))
        old_diff_route = mock.get(diff_old_url).mock(
            return_value=httpx.Response(200, content=pdf_bytes)
        )

        first = await sync_rules(data_dir=data_dir, latest_only=True, force=False)
        assert first.total_discovered == 3
        assert first.processed_count == 2  # excludes historical 2024 rulebook_diff
        assert first.downloaded_count == 2
        assert old_diff_route.call_count == 0

    # Change uploaded_at for Book 3 with identical PDF bytes -> downloads, skips parse
    parse_calls = 0
    import warules_mcp.sync as sync_mod

    original_parse = sync_mod.parse_pdf_file

    def counting_parse(*args, **kwargs):
        nonlocal parse_calls
        parse_calls += 1
        return original_parse(*args, **kwargs)

    monkeypatch.setattr(sync_mod, "parse_pdf_file", counting_parse)

    with respx.mock(assert_all_called=False) as mock:
        for dir_id, html in make_pages("2026-08-16 09:00").items():
            mock.get(f"{BASE_URL}?dir={dir_id}").mock(return_value=httpx.Response(200, text=html))
        book3_route = mock.get(book3_url).mock(
            return_value=httpx.Response(200, content=pdf_bytes)
        )
        diff_route = mock.get(diff_new_url).mock(
            return_value=httpx.Response(200, content=pdf_bytes)
        )

        second = await sync_rules(data_dir=data_dir, latest_only=True, force=False)

    assert second.downloaded_count == 1
    assert second.skipped_count == 1
    assert book3_route.call_count == 1
    assert diff_route.call_count == 0
    assert parse_calls == 0

    updated_manifest = load_manifest(data_dir / "manifest.json")
    book3_entry = next(e for e in updated_manifest.documents if e.doc_id == "extranet-6021")
    assert book3_entry.uploaded_at == "2026-08-16 09:00"


@pytest.mark.asyncio
async def test_sync_handles_scanned_and_http_error_pdfs_gracefully(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    scanned_url = "https://documents.worldarchery.sport/Policies/Scanned_Policy.pdf"
    broken_url = "https://documents.worldarchery.sport/Policies/Broken_Policy.pdf"

    pages = {
        "47": _wrap_table(_folder_row("77", "Policies")),
        "77": _wrap_table(
            _doc_row("7701", "Scanned_Policy.pdf", scanned_url, "2026-01-01 08:00"),
            _doc_row("7702", "Broken_Policy.pdf", broken_url, "2026-01-01 08:05"),
        ),
    }

    with respx.mock() as mock:
        for dir_id, html in pages.items():
            mock.get(f"{BASE_URL}?dir={dir_id}").mock(return_value=httpx.Response(200, text=html))
        mock.get(scanned_url).mock(
            return_value=httpx.Response(200, content=_make_scanned_pdf_bytes())
        )
        mock.get(broken_url).mock(return_value=httpx.Response(500, text="Server Error"))

        summary = await sync_rules(data_dir=data_dir, latest_only=True, force=False)

    assert summary.corpus_version is None
    assert summary.total_discovered == 2
    assert summary.processed_count == 2
    assert summary.downloaded_count == 1
    assert summary.error_count == 1

    manifest = load_manifest(data_dir / "manifest.json")
    entries = {e.doc_id: e for e in manifest.documents}
    assert entries["extranet-7701"].parse_status == "scanned_no_text"
    assert entries["extranet-7702"].parse_status == "error"


@pytest.mark.asyncio
async def test_sync_with_rfeta_es_enriches_title_and_reparse_local(
    tmp_data_dirs: dict[str, Path],
) -> None:
    data_dir = tmp_data_dirs["root"] / "data"
    book3_url = "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/EN/EN-Book_3_-_2026-08_15_Version.pdf"
    rfeta_rel = (
        "/normativas-reglamentos/reglas-de-tiro/interpretaciones/"
        "ano-2023/1792-23-dec-06/file"
    )
    rfeta_pdf_url = f"https://www.federarco.es{rfeta_rel}"
    rfeta_root = "https://www.federarco.es/normativas-reglamentos/reglas-de-tiro/interpretaciones"
    reg_rel = "/normativas-reglamentos/normativas/1780-campeonatos/file"
    reg_pdf_url = f"https://www.federarco.es{reg_rel}"

    book3_pdf = _make_pdf_bytes(
        [
            "Chapter 11 Barebow",
            "11.3.3 Camouflage Rules",
            "Athlete equipment shall not include camouflage colours of any kind.",
        ]
    )
    rfeta_es_pdf = _make_pdf_bytes(
        [
            "INTERPRETACION OFICIAL WA",
            "Concepto:",
            "CAMUFLAJE",
            "Número:",
            "23 DEC 06",
            "Artículos concernidos actuales: 11.3.3",
            "Libro 3, Capítulo 11, Artículo 11.3.3 sobre camuflaje.",
        ]
    )
    rfeta_reg_pdf = _make_pdf_bytes(
        [
            "2201 Normativa de Campeonatos RFETA",
            "CAPÍTULO 1. DISPOSICIONES GENERALES",
            "Artículo 1. Objeto de los campeonatos nacionales.",
        ]
    )
    rfeta_html = (
        '<div class="com_docman"><table>'
        '<tr class="docman_item"><td>'
        '<a class="docman_track_download" data-id="1792" data-title="23 DEC 06" '
        f'href="{rfeta_rel}" '
        'title="23 DEC 06.pdf" type="application/pdf"><span itemprop="name">23 DEC 06</span></a>'
        '</td><td class="koowa_table__dates">19 Dic 2023</td></tr>'
        "</table></div>"
    )
    rfeta_norm_html = (
        '<div class="com_docman"><table>'
        '<tr class="docman_item"><td>'
        '<a class="docman_track_download" data-id="1780" '
        'data-title="2201 Normativa de Campeonatos RFETA" '
        f'href="{reg_rel}" '
        'title="2201.pdf" type="application/pdf"><span itemprop="name">2201</span></a>'
        '</td><td class="koowa_table__dates">11 Nov 2026</td></tr>'
        "</table></div>"
    )
    empty_docman = '<div class="com_docman"><table></table></div>'

    pages = {
        "47": _wrap_table(_folder_row("761", "Rule_Book_versions")),
        "761": _wrap_table(_folder_row("762", "2026-08-15")),
        "762": _wrap_table(_folder_row("764", "EN")),
        "764": _wrap_table(
            _doc_row("6021", "EN-Book_3_-_2026-08_15_Version.pdf", book3_url, "2026-08-15 10:00")
        ),
    }

    with respx.mock(assert_all_called=False) as mock:
        for dir_id, html in pages.items():
            mock.get(f"{BASE_URL}?dir={dir_id}").mock(return_value=httpx.Response(200, text=html))
        mock.get(book3_url).mock(return_value=httpx.Response(200, content=book3_pdf))
        mock.get(rfeta_root).mock(return_value=httpx.Response(200, text=rfeta_html))
        mock.get("https://www.federarco.es/normativas-reglamentos/normativas").mock(
            return_value=httpx.Response(200, text=rfeta_norm_html)
        )
        for empty_path in (
            "/normativas-reglamentos/reglamentos",
            "/normativas-reglamentos/guias",
            "/jueces/normativas",
        ):
            mock.get(f"https://www.federarco.es{empty_path}").mock(
                return_value=httpx.Response(200, text=empty_docman)
            )
        mock.get(rfeta_pdf_url).mock(return_value=httpx.Response(200, content=rfeta_es_pdf))
        mock.get(reg_pdf_url).mock(return_value=httpx.Response(200, content=rfeta_reg_pdf))

        summary = await sync_rules(
            data_dir=data_dir,
            latest_only=True,
            force=False,
            include_rfeta_es=True,
        )

    assert summary.error_count == 0
    assert summary.downloaded_count == 3
    manifest = load_manifest(data_dir / "manifest.json")
    assert manifest.available_languages == ["en", "es"]
    assert "es" in manifest.detected_languages_upstream
    entries = {e.doc_id: e for e in manifest.documents}
    assert entries["rfeta-1792"].title == "23 DEC 06 — CAMUFLAJE"
    assert entries["rfeta-1792"].language == "es"
    assert entries["rfeta-1780"].category == "rfeta_regulation"
    assert entries["rfeta-1780"].title == "2201 Normativa de Campeonatos RFETA"
    assert (data_dir / "parsed" / entries["rfeta-1792"].parsed_path).exists()
    assert (data_dir / "parsed" / entries["rfeta-1780"].parsed_path).exists()

    reparse_summary = reparse_local(data_dir)
    assert reparse_summary["reparsed_count"] == 3
    assert reparse_summary["error_count"] == 0
