"""Tests for the World Archery extranet crawler (offline via respx)."""

import httpx
import pytest
import respx

from warules_mcp.crawler import CrawlResult, DiscoveredDocument, crawl_extranet, parse_extranet_page

BASE_URL = "https://extranet.worldarchery.sport/documents/"


def _folder_row(ref: str, name: str) -> str:
    return (
        f'<tr type="folder" ref="{ref}" fldName="{name}">'
        f'<td><a class="filename" href="?dir={ref}">{name}</a></td>'
        f"</tr>"
    )


def _doc_row(
    ref: str | None,
    filename: str,
    url: str,
    uploaded_at: str | None = None,
) -> str:
    ref_attr = f'ref="{ref}" ' if ref is not None else ""
    uploaded = f" <span>[Uploaded: {uploaded_at}]</span>" if uploaded_at else ""
    return (
        f'<tr {ref_attr}type="document" fileName="{filename}">'
        f'<td><a class="filename" href="{url}">{filename}</a>{uploaded}</td>'
        f"</tr>"
    )


def _wrap_table(*rows: str) -> str:
    return f"<html><body><table>{''.join(rows)}</table></body></html>"


def test_parse_extranet_page_extracts_folders_docs_and_uploaded_at() -> None:
    html = _wrap_table(
        _folder_row("61", "English"),
        _folder_row("65", "French"),
        _doc_row(
            "6021",
            "EN-Book_3_-_2026-08_15_Version.pdf",
            "https://documents.worldarchery.sport/Rules/EN-Book_3_-_2026-08_15_Version.pdf",
            uploaded_at="2026-08-15 10:30",
        ),
        _doc_row(
            None,
            "Kinesio_tape.pdf.pdf",
            "https://documents.worldarchery.sport/Interpretations/Kinesio_tape.pdf.pdf",
        ),
    )

    folders, docs = parse_extranet_page(html, dir_id="48", current_path="Interpretations")

    assert folders == [("61", "English"), ("65", "French")]
    assert len(docs) == 2

    first, second = docs
    assert isinstance(first, DiscoveredDocument)
    assert first.doc_id == "extranet-6021"
    assert first.title == "EN-Book_3_-_2026-08_15_Version.pdf"
    assert first.source_url == (
        "https://documents.worldarchery.sport/Rules/EN-Book_3_-_2026-08_15_Version.pdf"
    )
    assert first.source_dir_id == "48"
    assert first.source_path == "Interpretations"
    assert first.file_ext == "pdf"
    assert first.uploaded_at == "2026-08-15 10:30"
    assert first.language == "en"

    assert second.doc_id.startswith("extranet-")
    assert len(second.doc_id) > len("extranet-")
    assert second.uploaded_at is None
    assert second.file_ext == "pdf"

    # Deterministic fallback doc_id
    _, docs_repeat = parse_extranet_page(html, dir_id="48", current_path="Interpretations")
    assert docs_repeat[1].doc_id == second.doc_id


@pytest.mark.asyncio
async def test_crawl_extranet_recursive_dedup_and_language_filtering() -> None:
    dup_url = "https://documents.worldarchery.sport/Interpretations/Inactive_Interpretations_2022-08-15.pdf"

    pages = {
        "47": _wrap_table(
            _folder_row("761", "Rule_Book_versions"),
            _folder_row("48", "Interpretations"),
            _folder_row("64", "Bylaws"),
            _folder_row("77", "Policies"),
            _folder_row("1003", "Appeals"),
            _folder_row("60", "French"),
            _doc_row(
                "5001",
                "Constitution_and_Rules_Form1.doc",
                "https://documents.worldarchery.sport/Forms/Constitution_and_Rules_Form1.doc",
                "2023-05-01 08:00",
            ),
        ),
        "761": _wrap_table(
            _folder_row("762", "2026-08-15"),
            _folder_row("763", "2024-01-15"),
        ),
        "762": _wrap_table(
            _folder_row("764", "EN"),
            _folder_row("765", "FR"),
        ),
        "764": _wrap_table(
            _doc_row(
                "6021",
                "EN-Book_3_-_2026-08_15_Version.pdf",
                "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/EN/EN-Book_3_-_2026-08_15_Version.pdf",
                "2026-08-15 12:00",
            ),
            _doc_row(
                "6022",
                "EN-Book_5_-_Difference_2026-08-15_Version.pdf",
                "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/EN/EN-Book_5_-_Difference_2026-08-15_Version.pdf",
                "2026-08-15 12:05",
            ),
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
        "48": _wrap_table(
            _folder_row("61", "English"),
            _folder_row("65", "French"),
            _doc_row(
                "4801",
                "Inactive_Interpretations_2022-08-15.pdf",
                dup_url,
                "2022-08-15 11:00",
            ),
        ),
        "61": _wrap_table(
            _doc_row(
                "6101",
                "Inactive_Interpretations_2022-08-15.pdf",
                dup_url,
                "2022-08-15 11:00",
            ),
            _doc_row(
                "6102",
                "2025 - 21 Octobre - Image Stabilised Binoculars",
                "https://documents.worldarchery.sport/Interpretations/2025-10-21_Binoculars.pdf",
                "2025-10-21 14:30",
            ),
        ),
        "64": _wrap_table(_folder_row("66", "English")),
        "66": _wrap_table(_folder_row("67", "2021-2023")),
        "67": _wrap_table(_folder_row("68", "Subfolder")),
        "68": _wrap_table(
            _doc_row(
                "6801",
                "Bylaw_Equipment_Update.pdf",
                "https://documents.worldarchery.sport/Bylaws/2021-2023/Subfolder/Bylaw_Equipment_Update.pdf",
                "2022-06-01 16:45",
            )
        ),
        "77": _wrap_table(
            _doc_row(
                "7701",
                "Para_Classification_Policy.pdf",
                "https://documents.worldarchery.sport/Policies/Para_Classification_Policy.pdf",
            )
        ),
        "1003": _wrap_table(
            _doc_row(
                "10031",
                "Appeal_Procedure.pdf",
                "https://documents.worldarchery.sport/Appeals/Appeal_Procedure.pdf",
            )
        ),
        "60": _wrap_table(
            _doc_row(
                "9901",
                "FR-Livre_1.pdf",
                "https://documents.worldarchery.sport/French/FR-Livre_1.pdf",
            )
        ),
        "65": _wrap_table(
            _doc_row(
                "9902",
                "FR-Interpretation.pdf",
                "https://documents.worldarchery.sport/Interpretations/FR-Interpretation.pdf",
            )
        ),
        "765": _wrap_table(
            _doc_row(
                "9903",
                "FR-Livre_3.pdf",
                "https://documents.worldarchery.sport/Rule_Book_versions/2026-08-15/FR/FR-Livre_3.pdf",
            )
        ),
    }

    with respx.mock(assert_all_called=False) as mock:
        for dir_id, html in pages.items():
            mock.get(f"{BASE_URL}?dir={dir_id}").mock(return_value=httpx.Response(200, text=html))

        result = await crawl_extranet(root_dir_id="47", base_url=BASE_URL, languages=("en",))
        requested_urls = {str(call.request.url) for call in mock.calls}

    assert isinstance(result, CrawlResult)
    assert result.detected_languages_upstream == ["en", "fr"]

    # French folders must NOT be crawled when languages=("en",)
    assert f"{BASE_URL}?dir=47" in requested_urls
    assert f"{BASE_URL}?dir=60" not in requested_urls
    assert f"{BASE_URL}?dir=65" not in requested_urls
    assert f"{BASE_URL}?dir=765" not in requested_urls
    assert all(doc.language == "en" for doc in result.documents)

    # Deduplication keeps deeper path (?dir=61: Interpretations/English) over ?dir=48
    inactive_docs = [d for d in result.documents if d.source_url == dup_url]
    assert len(inactive_docs) == 1
    assert inactive_docs[0].source_dir_id == "61"
    assert inactive_docs[0].source_path == "Interpretations/English"

    # Multi-level (>2) recursive discovery in Bylaws
    bylaw_docs = [d for d in result.documents if d.doc_id == "extranet-6801"]
    assert len(bylaw_docs) == 1
    assert bylaw_docs[0].source_path == "Bylaws/English/2021-2023/Subfolder"

    # All expected English docs discovered (9 unique docs)
    assert len(result.documents) == 9
    form_doc = next(d for d in result.documents if d.doc_id == "extranet-5001")
    assert form_doc.file_ext == "doc"
    assert form_doc.uploaded_at == "2023-05-01 08:00"


@pytest.mark.asyncio
async def test_crawl_extranet_cycle_prevention_and_explicit_fr_language() -> None:
    pages = {
        "47": _wrap_table(
            _folder_row("10", "SubA"),
            _folder_row("60", "French"),
        ),
        "10": _wrap_table(
            _folder_row("47", "BackToRoot"),
            _folder_row("10", "SelfLoop"),
            _doc_row(
                "101",
                "Policy.pdf",
                "https://documents.worldarchery.sport/SubA/Policy.pdf",
            ),
        ),
        "60": _wrap_table(
            _doc_row(
                "601",
                "FR-Regles.pdf",
                "https://documents.worldarchery.sport/French/FR-Regles.pdf",
            )
        ),
    }

    with respx.mock() as mock:
        for dir_id, html in pages.items():
            mock.get(f"{BASE_URL}?dir={dir_id}").mock(return_value=httpx.Response(200, text=html))

        async with httpx.AsyncClient() as client:
            result = await crawl_extranet(
                root_dir_id="47",
                base_url=BASE_URL,
                languages=("en", "fr"),
                client=client,
            )
        call_count = len(mock.calls)

    # Each directory visited exactly once despite cycle
    assert call_count == 3
    assert result.detected_languages_upstream == ["en", "fr"]
    assert len(result.documents) == 2
    fr_doc = next(d for d in result.documents if d.doc_id == "extranet-601")
    assert fr_doc.language == "fr"
