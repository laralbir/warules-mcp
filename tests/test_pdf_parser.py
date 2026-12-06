"""Tests for PDF parsing, header/footer cleaning, table extraction, and segmentation."""

from pathlib import Path

import pymupdf

from warules_mcp.pdf_parser import PdfParseResult, parse_pdf_file


def _create_rulebook_pdf(pdf_path: Path) -> None:
    doc = pymupdf.open()

    # Page 1: Front Matter + Chapter 11 + Article 11.1
    page1 = doc.new_page()
    page1.insert_text((50, 40), "World Archery Official Rules")
    page1.insert_text((50, 70), "Preface and general introduction to Book 3.")
    page1.insert_text((50, 110), "Chapter 11 Barebow")
    page1.insert_text((50, 135), "11.1 Bows")
    page1.insert_text((50, 155), "A barebow must fit through a 12.2 cm ring.")
    page1.insert_text((50, 780), "World Archery Rulebook - Book 3")

    # Page 2: Continuation of 11.1 + Article 11.1.2 + drawn table
    page2 = doc.new_page()
    page2.insert_text((50, 60), "Additional bow specifications apply.")
    page2.insert_text((50, 90), "11.1.2 Arrows and Weights")
    page2.insert_text((50, 110), "See Book 3, Art. 11.4.2.1 for arrow diameter limits.")

    x0, y0, cw, ch = 50, 140, 130, 24
    rows = [["Division", "Distance"], ["Barebow", "50 m"], ["Recurve", "70 m"]]
    for r_idx, row in enumerate(rows):
        for c_idx, cell in enumerate(row):
            rect = pymupdf.Rect(
                x0 + c_idx * cw,
                y0 + r_idx * ch,
                x0 + (c_idx + 1) * cw,
                y0 + (r_idx + 1) * ch,
            )
            page2.draw_rect(rect)
            page2.insert_text((rect.x0 + 6, rect.y0 + 16), cell)

    page2.insert_text((50, 780), "World Archery Rulebook - Book 3")

    doc.save(pdf_path)
    doc.close()


def _create_scanned_pdf(pdf_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.draw_rect(pymupdf.Rect(50, 50, 300, 300), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
    doc.save(pdf_path)
    doc.close()


def _create_interpretation_pdf(pdf_path: Path) -> None:
    doc = pymupdf.open()
    page1 = doc.new_page()
    page1.insert_text((50, 40), "Page 1")
    page1.insert_text((50, 80), "Interpretation: Use of Kinesio Tape")
    page1.insert_text(
        (50, 110),
        "The committee reviewed Book 3, Art. 11.4.2.1 and Article 22.1.",
    )
    page2 = doc.new_page()
    page2.insert_text((50, 40), "Page 1")
    page2.insert_text(
        (50, 80),
        "Conclusion: Kinesio tape is permitted under Rule 11.1.2.",
    )
    doc.save(pdf_path)
    doc.close()


def test_parse_rulebook_pdf_chapters_articles_tables_and_footers(tmp_path: Path) -> None:
    pdf_path = tmp_path / "book3.pdf"
    _create_rulebook_pdf(pdf_path)

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="extranet-100",
        title="Book 3 - Target Archery",
        language="en",
        category="rulebook",
        status="active",
        book="3",
    )

    assert isinstance(result, PdfParseResult)
    assert result.parse_status == "parsed"
    assert result.parse_error is None
    assert result.page_count == 2
    assert len(result.sections) == 3

    front, art_11_1, art_11_1_2 = result.sections

    assert front.article_ref is None
    assert front.title == "Front Matter"
    assert "Preface" in front.body
    assert front.page_start == 1
    assert front.page_end == 1
    assert front.order_index == 0

    assert art_11_1.book == "3"
    assert art_11_1.chapter == "Chapter 11 Barebow"
    assert art_11_1.article_ref == "11.1"
    assert "Bows" in art_11_1.title
    assert "12.2 cm ring" in art_11_1.body
    assert "Additional bow specifications" in art_11_1.body
    assert art_11_1.page_start == 1
    assert art_11_1.page_end == 2
    assert art_11_1.order_index == 1

    assert art_11_1_2.chapter == "Chapter 11 Barebow"
    assert art_11_1_2.article_ref == "11.1.2"
    assert art_11_1_2.page_start == 2
    assert art_11_1_2.page_end == 2
    assert art_11_1_2.order_index == 2
    assert "Book 3, 11.4.2.1" in art_11_1_2.referenced_articles

    # Repeated footer must be stripped
    for section in result.sections:
        assert "World Archery Rulebook - Book 3" not in section.body

    # Markdown table present and cell text not duplicated outside the table
    assert "| Division | Distance |" in art_11_1_2.body
    assert "| Barebow | 50 m |" in art_11_1_2.body
    assert "| Recurve | 70 m |" in art_11_1_2.body
    assert art_11_1_2.body.count("Barebow") == 1


def test_parse_scanned_pdf_returns_scanned_no_text(tmp_path: Path) -> None:
    pdf_path = tmp_path / "scanned.pdf"
    _create_scanned_pdf(pdf_path)

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="extranet-101",
        title="Scanned Rulebook",
        language="en",
        category="rulebook",
        status="active",
        book="1",
    )

    assert result.parse_status == "scanned_no_text"
    assert result.page_count == 1
    assert result.sections == []
    assert result.parse_error is None


def test_parse_corrupt_or_missing_pdf_returns_error(tmp_path: Path) -> None:
    corrupt_path = tmp_path / "corrupt.pdf"
    corrupt_path.write_bytes(b"not a valid pdf file")

    result_corrupt = parse_pdf_file(
        pdf_path=corrupt_path,
        doc_id="extranet-102",
        title="Corrupt PDF",
        language="en",
        category="policy",
        status="active",
    )
    assert result_corrupt.parse_status == "error"
    assert result_corrupt.sections == []
    assert result_corrupt.parse_error

    missing_path = tmp_path / "does_not_exist.pdf"
    result_missing = parse_pdf_file(
        pdf_path=missing_path,
        doc_id="extranet-103",
        title="Missing PDF",
        language="en",
        category="policy",
        status="active",
    )
    assert result_missing.parse_status == "error"
    assert result_missing.sections == []
    assert result_missing.parse_error


def test_parse_interpretation_pdf_extracts_sections_and_cross_refs(tmp_path: Path) -> None:
    pdf_path = tmp_path / "interpretation.pdf"
    _create_interpretation_pdf(pdf_path)

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="extranet-104",
        title="Use of Kinesio Tape",
        language="en",
        category="interpretation",
        status="active",
    )

    assert result.parse_status == "parsed"
    assert result.page_count == 2
    assert len(result.sections) >= 1
    combined_body = "\n".join(s.body for s in result.sections)
    assert "Page 1" not in combined_body
    all_refs = [ref for s in result.sections for ref in s.referenced_articles]
    assert "Book 3, 11.4.2.1" in all_refs
    assert "22.1" in all_refs
    assert "11.1.2" in all_refs
    assert result.sections[0].page_start == 1
    assert result.sections[-1].page_end == 2


def test_parse_rulebook_appendix_and_varying_page_numbers(tmp_path: Path) -> None:
    pdf_path = tmp_path / "appendix.pdf"
    doc = pymupdf.open()
    for page_idx, lines in enumerate(
        [
            ["Chapter 12 Targets", "12.1 Face Sizes", "Standard target faces apply."],
            ["Appendix 1. Target Dimensions", "122 cm and 80 cm faces."],
            ["Appendix 2", "Field archery targets."],
        ],
        start=1,
    ):
        page = doc.new_page()
        for idx, line in enumerate(lines):
            page.insert_text((50, 60 + idx * 24), line)
        page.insert_text((50, 780), f"Page {page_idx}")
    doc.save(pdf_path)
    doc.close()

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="extranet-105",
        title="Book 3 Appendix",
        language="en",
        category="rulebook",
        status="active",
        book="3",
    )

    assert result.parse_status == "parsed"
    assert result.page_count == 3
    assert [s.article_ref for s in result.sections] == ["12.1", "Appendix 1", "Appendix 2"]
    assert result.sections[1].title == "Target Dimensions"
    assert result.sections[2].title == "Appendix 2"
    for section in result.sections:
        assert "Page 1" not in section.body
        assert "Page 2" not in section.body
        assert "Page 3" not in section.body


def test_parse_bylaw_with_multiple_headings(tmp_path: Path) -> None:
    pdf_path = tmp_path / "bylaw.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((50, 60), "Bylaw 1 Equipment Update")
    p1.insert_text((50, 85), "Amends Book 3, Art. 11.4.2.1 effective immediately.")
    p1.insert_text((50, 120), "Bylaw 2 Scoring Update")
    p1.insert_text((50, 145), "See Article 14.2 for tie-breaks.")
    doc.save(pdf_path)
    doc.close()

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="extranet-106",
        title="Bylaws 2025-2027",
        language="en",
        category="bylaw",
        status="active",
    )

    assert result.parse_status == "parsed"
    assert len(result.sections) == 2
    assert result.sections[0].title == "Bylaw 1 Equipment Update"
    assert result.sections[0].referenced_articles == ["Book 3, 11.4.2.1"]
    assert result.sections[1].title == "Bylaw 2 Scoring Update"
    assert result.sections[1].referenced_articles == ["14.2"]


def test_parse_pdf_normalizes_private_use_bullet_glyphs(tmp_path: Path) -> None:
    pdf_path = tmp_path / "bullets.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), "11.1.2 Positions on shooting line")
    page.insert_text((50, 85), "\uf0a7 Athlete A shoots on the left.")
    page.insert_text((50, 110), "\uf0b7 Athlete B shoots on the right.")
    doc.save(pdf_path)
    doc.close()

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="extranet-107",
        title="Bullets Rulebook",
        language="en",
        category="rulebook",
        status="active",
        book="3",
    )

    assert result.parse_status == "parsed"
    assert len(result.sections) == 1
    body = result.sections[0].body
    assert "- Athlete A shoots on the left." in body
    assert "- Athlete B shoots on the right." in body
    assert "\uf0a7" not in body
    assert "\uf0b7" not in body

    from warules_mcp.pdf_parser import _normalize_pdf_line

    assert _normalize_pdf_line("\uf0a7 Direct glyph bullet") == "- Direct glyph bullet"


def test_parse_rfeta_regulation_segments_spanish_headings(tmp_path: Path) -> None:
    pdf_path = tmp_path / "rfeta_reg.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((50, 50), "2201 Normativa de Campeonatos RFETA")
    p1.insert_text((50, 80), "CAPÍTULO 1. DISPOSICIONES GENERALES")
    p1.insert_text((50, 105), "Texto introductorio del capítulo primero.")
    p1.insert_text((50, 140), "Artículo 2. Inscripciones")
    p1.insert_text((50, 165), "Los deportistas deberán estar federados.")
    p1.insert_text((50, 200), "ANEXO I. CATEGORÍAS")
    p1.insert_text((50, 225), "Tabla oficial de categorías RFETA.")
    doc.save(pdf_path)
    doc.close()

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="rfeta-1780",
        title="2201 Normativa de Campeonatos RFETA",
        language="es",
        category="rfeta_regulation",
        status="active",
    )

    assert result.parse_status == "parsed"
    titles = [s.title for s in result.sections]
    assert titles == [
        "2201 Normativa de Campeonatos RFETA",
        "CAPÍTULO 1. DISPOSICIONES GENERALES",
        "Artículo 2. Inscripciones",
        "ANEXO I. CATEGORÍAS",
    ]


def test_parse_rulebook_skips_toc_dot_leader_lines(tmp_path: Path) -> None:
    pdf_path = tmp_path / "toc_rulebook.pdf"
    doc = pymupdf.open()

    p1 = doc.new_page()
    p1.insert_text((50, 50), "TABLE OF CONTENTS")
    p1.insert_text((50, 80), "Chapter 13 Shooting " + ("." * 40) + " 25")
    p1.insert_text((50, 105), "13.3. LOSING THE SCORE OF AN ARROW: " + ("." * 40) + " 27")

    p2 = doc.new_page()
    p2.insert_text((50, 50), "Chapter 13 Shooting")
    p2.insert_text((50, 80), "13.3 Losing the Score of an Arrow:")
    p2.insert_text((50, 105), "An arrow leaves the bow accidentally and may lose its score.")

    doc.save(pdf_path)
    doc.close()

    result = parse_pdf_file(
        pdf_path=pdf_path,
        doc_id="extranet-7778",
        title="EN-Book_3_-_2026-08_15_Version",
        language="en",
        category="rulebook",
        status="active",
        book="3",
    )

    assert result.parse_status == "parsed"
    matching = [s for s in result.sections if s.article_ref == "13.3"]
    assert len(matching) == 1
    assert matching[0].section_id == "extranet-7778#13.3"
    assert matching[0].page_start == 2
    assert "leaves the bow accidentally" in matching[0].body
    assert "...." not in matching[0].title
    assert all("...." not in s.body for s in result.sections)
