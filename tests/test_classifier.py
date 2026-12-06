"""Tests for document classification and corpus version detection."""

from warules_mcp.classifier import (
    ClassifiedDocument,
    classify_discovered_documents,
    classify_document,
    detect_latest_rulebook_version,
)
from warules_mcp.crawler import DiscoveredDocument


def _make_doc(
    *,
    doc_id: str = "extranet-1",
    title: str,
    source_path: str,
    source_url: str | None = None,
    file_ext: str = "pdf",
    source_dir_id: str = "1",
    language: str = "en",
) -> DiscoveredDocument:
    return DiscoveredDocument(
        doc_id=doc_id,
        title=title,
        source_url=source_url or f"https://documents.worldarchery.sport/{title}",
        source_dir_id=source_dir_id,
        source_path=source_path,
        file_ext=file_ext,
        language=language,
    )


def test_detect_latest_rulebook_version() -> None:
    docs = [
        _make_doc(
            doc_id="1",
            title="EN-Book_1_-_2024-01-15_Version.pdf",
            source_path="Rule_Book_versions/2024-01-15/EN",
        ),
        _make_doc(
            doc_id="2",
            title="EN-Book_3_-_2026-08_15_Version.pdf",
            source_path="Rule_Book_versions/2026-08-15/EN",
        ),
        _make_doc(
            doc_id="3",
            title="EN-Book_2_-_2025-04-01_Version.pdf",
            source_path="Rule_Book_versions/2025-04-01/EN",
        ),
        _make_doc(
            doc_id="4",
            title="Inactive_Interpretations_2022-08-15.pdf",
            source_path="Interpretations/English",
        ),
    ]
    assert detect_latest_rulebook_version(docs) == "2026-08-15"
    assert detect_latest_rulebook_version([docs[3]]) is None


def test_classify_rulebook_active_historical_and_diff() -> None:
    latest = "2026-08-15"

    book3 = classify_document(
        _make_doc(
            title="EN-Book_3_-_2026-08_15_Version.pdf",
            source_path="Rule_Book_versions/2026-08-15/EN",
        ),
        latest,
    )
    assert isinstance(book3, ClassifiedDocument)
    assert book3.category == "rulebook"
    assert book3.book == "3"
    assert book3.version_date == "2026-08-15"
    assert book3.status == "active"
    assert book3.parse_status == "parsed"

    book51 = classify_document(
        _make_doc(
            title="EN-Book_5.1_Para_Archery_Classification_Rules_and_Regulations_2026-08-15_Version.pdf",
            source_path="Rule_Book_versions/2026-08-15/EN",
        ),
        latest,
    )
    assert book51.book == "5.1"
    assert book51.category == "rulebook"
    assert book51.status == "active"

    diff_singular = classify_document(
        _make_doc(
            title="EN-Book_5_-_Difference_2026-08-15_Version.pdf",
            source_path="Rule_Book_versions/2026-08-15/EN",
        ),
        latest,
    )
    assert diff_singular.category == "rulebook_diff"
    assert diff_singular.status == "reference"
    assert diff_singular.book == "5"

    diff_plural = classify_document(
        _make_doc(
            title="EN-Book_2_-_Differences_-_2026-08_15_Version.pdf",
            source_path="Rule_Book_versions/2026-08-15/EN",
        ),
        latest,
    )
    assert diff_plural.category == "rulebook_diff"
    assert diff_plural.status == "reference"
    assert diff_plural.book == "2"
    assert diff_plural.version_date == "2026-08-15"

    historical = classify_document(
        _make_doc(
            title="EN-Book_1_-_2024-01-15_Version.pdf",
            source_path="Rule_Book_versions/2024-01-15/EN",
        ),
        latest,
    )
    assert historical.category == "rulebook"
    assert historical.book == "1"
    assert historical.version_date == "2024-01-15"
    assert historical.status == "historical"


def test_classify_interpretations_bylaws_policies_appeals_and_forms() -> None:
    inactive_interp = classify_document(
        _make_doc(
            title="Inactive_Interpretations_2022-08-15.pdf",
            source_path="Interpretations/English",
        ),
        "2026-08-15",
    )
    assert inactive_interp.category == "interpretation"
    assert inactive_interp.status == "inactive"
    assert inactive_interp.version_date == "2022-08-15"

    undated_interp = classify_document(
        _make_doc(
            title="Kinesio_tape.pdf.pdf",
            source_path="Interpretations/English",
        ),
        "2026-08-15",
    )
    assert undated_interp.category == "interpretation"
    assert undated_interp.status == "active"
    assert undated_interp.version_date is None

    sport_leggings = classify_document(
        _make_doc(
            title="Sport_Leggings.pdf",
            source_path="Interpretations/English",
        ),
        "2026-08-15",
    )
    assert sport_leggings.category == "interpretation"
    assert sport_leggings.status == "active"
    assert sport_leggings.version_date is None

    octobre_interp = classify_document(
        _make_doc(
            title="2025 - 21 Octobre - Image Stabilised Binoculars",
            source_path="Interpretations/English/2025-2027",
        ),
        "2026-08-15",
    )
    assert octobre_interp.category == "interpretation"
    assert octobre_interp.status == "active"
    assert octobre_interp.period == "2025-2027"
    assert octobre_interp.version_date == "2025-10-21"

    aug_interp = classify_document(
        _make_doc(
            title="2026 - 04 Aug - Sight Pins",
            source_path="Interpretations/English/2025-2027",
        ),
        "2026-08-15",
    )
    assert aug_interp.version_date == "2026-08-04"

    dec_interp = classify_document(
        _make_doc(
            title="2023 - 15 December - Arrow Rest",
            source_path="Interpretations/English",
        ),
        "2026-08-15",
    )
    assert dec_interp.version_date == "2023-12-15"

    bylaw = classify_document(
        _make_doc(
            title="Bylaw_Equipment.pdf",
            source_path="Bylaws/English/2021-2023/Subfolder",
        ),
        "2026-08-15",
    )
    assert bylaw.category == "bylaw"
    assert bylaw.status == "active"
    assert bylaw.period == "2021-2023"

    policy = classify_document(
        _make_doc(title="Para_Policy.pdf", source_path="Policies"),
        "2026-08-15",
    )
    assert policy.category == "policy"
    assert policy.status == "active"

    appeal = classify_document(
        _make_doc(title="Appeal_Form.pdf", source_path="Appeals"),
        "2026-08-15",
    )
    assert appeal.category == "appeal"
    assert appeal.status == "active"

    form = classify_document(
        _make_doc(
            title="Constitution_and_Rules_Form1.doc",
            source_path="",
            file_ext="doc",
        ),
        "2026-08-15",
    )
    assert form.category == "form"
    assert form.status == "reference"
    assert form.parse_status == "unsupported_format"


def test_classify_discovered_documents_computes_corpus_version() -> None:
    docs = [
        _make_doc(
            doc_id="extranet-1",
            title="EN-Book_1_-_2024-01-15_Version.pdf",
            source_path="Rule_Book_versions/2024-01-15/EN",
        ),
        _make_doc(
            doc_id="extranet-2",
            title="EN-Book_3_-_2026-08_15_Version.pdf",
            source_path="Rule_Book_versions/2026-08-15/EN",
        ),
        _make_doc(
            doc_id="extranet-3",
            title="Constitution_and_Rules_Form1.doc",
            source_path="",
            file_ext="doc",
        ),
    ]

    corpus_version, classified = classify_discovered_documents(docs)
    assert corpus_version == "2026-08-15"
    assert len(classified) == 3
    assert classified[0].status == "historical"
    assert classified[1].status == "active"
    assert classified[2].parse_status == "unsupported_format"


def test_classify_no_longer_in_effect_and_historical_bylaw_periods() -> None:
    docs = [
        _make_doc(
            doc_id="interp-old",
            title="NO LONGER IN EFFECT - Barebow Vibration Dampening",
            source_path="Interpretations/English",
        ),
        _make_doc(
            doc_id="bylaw-2013",
            title="Antidoping Code",
            source_path="Bylaws/English/2013-2015",
        ),
        _make_doc(
            doc_id="bylaw-2019",
            title="8.12.2019 EB 14 - Appendix 4 - Effective 15 Jan 2020",
            source_path="Bylaws/English/2019-2021",
        ),
        _make_doc(
            doc_id="bylaw-2023",
            title="01-FRA-Bylaw-Run-Archery",
            source_path="Bylaws/English/2023-2025",
        ),
    ]
    _, classified = classify_discovered_documents(docs)
    by_id = {c.discovered.doc_id: c for c in classified}
    assert by_id["interp-old"].status == "inactive"
    assert by_id["bylaw-2013"].status == "historical"
    assert by_id["bylaw-2019"].status == "historical"
    assert by_id["bylaw-2023"].status == "active"
