"""PDF extraction, cleaning, table Markdown conversion, and structural segmentation."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pymupdf
from pydantic import BaseModel, Field

from warules_mcp.cross_refs import extract_referenced_article_strings
from warules_mcp.models import (
    DocumentCategory,
    DocumentStatus,
    ParsedSection,
    ParseStatus,
    normalize_article_ref,
)

_MIN_TEXT_CHARS = 20

_PAGE_NUM_RE = re.compile(
    r"^(?:page\s+)?\d+(?:\s*(?:of|/)\s*\d+)?$",
    re.IGNORECASE,
)
_CHAPTER_RE = re.compile(r"^(Chapter\s+\d+.*)$", re.IGNORECASE)
_ARTICLE_RE = re.compile(r"^(?P<ref>\d+(?:\.\d+){1,4})\.?(?:\s+(?P<rest>.*))?$")
_APPENDIX_LINE_RE = re.compile(
    r"^(?P<ref>Appendix\s+\d+)\.?(?:\s*[-–:]?\s*(?P<rest>.*))?$",
    re.IGNORECASE,
)
_UNIT_START_RE = re.compile(
    r"^(?:mm|cm|dm|km|m|kg|lbs?|oz|inch(?:es)?|ft|yds?|sec|min|hz|mph|fps|%)\b|^%",
    re.IGNORECASE,
)
_OTHER_HEADING_RE = re.compile(
    r"^(?:Question\s+\d+|Interpretation\s+\d+|Decision\s+\d+|Section\s+\d+|Bylaw\s+\d+|Chapter\s+\d+)\b.*",
    re.IGNORECASE,
)
_TOC_LINE_RE = re.compile(r"(?:\.{4,}|(?:\.\s*){4,})\s*\d+\s*$")
_RFETA_HEADING_RE = re.compile(
    r"^(?:CAP[IÍ]TULO|T[IÍ]TULO|ART[IÍ]CULO|SECCI[OÓ]N|ANEXO|DISPOSICI[OÓ]N)"
    r"\s+(?:\d+(?:\.\d+)*|[IVXLCDM]+|\w+)\b.*",
    re.IGNORECASE,
)
_BULLET_PREFIX_RE = re.compile(r"^(?:[\uE000-\uF8FF•▪▫■□◦‣●]+\s*|·\s+)")
_PRIVATE_USE_RE = re.compile(r"[\uE000-\uF8FF]+")


def _normalize_pdf_line(raw: str) -> str:
    """Normalize PDF private-use bullet glyphs into clean Markdown list prefixes."""
    stripped = raw.strip()
    if not stripped:
        return ""
    if _BULLET_PREFIX_RE.match(stripped):
        remainder = _BULLET_PREFIX_RE.sub("", stripped).strip()
        stripped = f"- {remainder}" if remainder else ""
    return _PRIVATE_USE_RE.sub("", stripped).strip()


class PdfParseResult(BaseModel):
    """Outcome of parsing a PDF document into structured sections."""

    parse_status: ParseStatus
    page_count: int = 0
    sections: list[ParsedSection] = Field(default_factory=list)
    parse_error: str | None = None


def _clean_cell(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value).strip().replace("|", "\\|")


def _format_table_markdown(raw_rows: list[list[str | None]]) -> str:
    """Convert extracted PyMuPDF table rows into a clean Markdown table."""
    cleaned = [[_clean_cell(cell) for cell in row] for row in raw_rows]
    cleaned = [row for row in cleaned if any(cell for cell in row)]
    if not cleaned:
        return ""

    max_cols = max(len(row) for row in cleaned)
    padded = [row + [""] * (max_cols - len(row)) for row in cleaned]

    keep_cols = [
        col_idx
        for col_idx in range(max_cols)
        if any(row[col_idx] for row in padded)
    ]
    if not keep_cols:
        return ""

    compact = [[row[c] for c in keep_cols] for row in padded]
    header = compact[0]
    separator = ["---"] * len(header)
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
    ]
    for row in compact[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _overlaps_table(block_rect: pymupdf.Rect, table_rects: list[pymupdf.Rect]) -> bool:
    area = block_rect.get_area()
    if area <= 0:
        return False
    for table_rect in table_rects:
        intersection = block_rect & table_rect
        if not intersection.is_empty and (intersection.get_area() / area) >= 0.4:
            return True
    return False


def _extract_page_lines(page: pymupdf.Page) -> list[tuple[str, bool]]:
    """Extract ordered (line_text, is_table_line) entries for a single PDF page."""
    table_items: list[tuple[float, float, list[str], bool]] = []
    table_rects: list[pymupdf.Rect] = []

    if hasattr(page, "find_tables"):
        finder = page.find_tables()
        for table in getattr(finder, "tables", []):
            md = _format_table_markdown(table.extract())
            if not md:
                continue
            rect = pymupdf.Rect(table.bbox)
            table_rects.append(rect)
            table_items.append((rect.y0, rect.x0, md.splitlines(), True))

    text_items: list[tuple[float, float, list[str], bool]] = []
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text, _block_no, block_type = block
        if block_type != 0:
            continue
        block_rect = pymupdf.Rect(x0, y0, x1, y1)
        if _overlaps_table(block_rect, table_rects):
            continue
        lines = [
            norm for ln in str(text).splitlines() if (norm := _normalize_pdf_line(ln))
        ]
        if lines:
            text_items.append((y0, x0, lines, False))

    combined = sorted(text_items + table_items, key=lambda item: (item[0], item[1]))
    page_lines: list[tuple[str, bool]] = []
    for _y0, _x0, lines, is_table in combined:
        for line in lines:
            page_lines.append((line, is_table))
    return page_lines


def _strip_repeated_edge_lines(
    pages_lines: list[list[tuple[str, bool]]],
) -> list[list[tuple[str, bool]]]:
    """Remove repeated header/footer lines appearing on >= 50% of pages."""
    page_count = len(pages_lines)
    if page_count < 2:
        return pages_lines

    cleaned = [list(lines) for lines in pages_lines]
    min_repeat = max(2, (page_count + 1) // 2)
    for _pass in range(2):
        first_counts: Counter[str] = Counter()
        last_counts: Counter[str] = Counter()
        first_page_nums = 0
        last_page_nums = 0

        for lines in cleaned:
            if not lines:
                continue
            first_text, first_is_table = lines[0]
            if not first_is_table:
                first_counts[first_text] += 1
                if _PAGE_NUM_RE.match(first_text):
                    first_page_nums += 1
            last_text, last_is_table = lines[-1]
            if not last_is_table:
                last_counts[last_text] += 1
                if _PAGE_NUM_RE.match(last_text):
                    last_page_nums += 1

        repeated_headers = {
            text for text, count in first_counts.items() if count >= min_repeat
        }
        repeated_footers = {
            text for text, count in last_counts.items() if count >= min_repeat
        }
        strip_first_num = first_page_nums >= min_repeat
        strip_last_num = last_page_nums >= min_repeat

        if (
            not repeated_headers
            and not repeated_footers
            and not strip_first_num
            and not strip_last_num
        ):
            break

        for lines in cleaned:
            if lines and not lines[0][1]:
                first_text = lines[0][0]
                if first_text in repeated_headers or (
                    strip_first_num and _PAGE_NUM_RE.match(first_text)
                ):
                    lines.pop(0)
            if lines and not lines[-1][1]:
                last_text = lines[-1][0]
                if last_text in repeated_footers or (
                    strip_last_num and _PAGE_NUM_RE.match(last_text)
                ):
                    lines.pop()

    return cleaned


def _is_non_article_numeric_line(raw_ref: str, rest: str) -> bool:
    parts = raw_ref.split(".")
    if any(len(part) >= 4 for part in parts):
        return True
    if any(len(part) >= 2 and part.startswith("0") for part in parts):
        return True
    if parts[0] == "0":
        return True
    return bool(len(parts) == 2 and rest and _UNIT_START_RE.match(rest.strip()))


def _make_section_id(
    doc_id: str,
    article_ref: str | None,
    order_index: int,
    seen_ids: set[str],
) -> str:
    candidate = f"{doc_id}#{article_ref}" if article_ref else f"{doc_id}#{order_index:04d}"
    if candidate in seen_ids:
        candidate = f"{doc_id}#{order_index:04d}"
    while candidate in seen_ids:
        candidate = f"{candidate}-{order_index}"
    seen_ids.add(candidate)
    return candidate


def _build_section(
    *,
    doc_id: str,
    language: str,
    category: DocumentCategory,
    status: DocumentStatus,
    book: str | None,
    chapter: str | None,
    article_ref: str | None,
    title: str,
    lines: list[str],
    page_start: int,
    page_end: int,
    order_index: int,
    seen_ids: set[str],
) -> ParsedSection:
    body = "\n".join(lines).strip()
    refs = extract_referenced_article_strings(f"{title}\n{body}")
    return ParsedSection(
        section_id=_make_section_id(doc_id, article_ref, order_index, seen_ids),
        doc_id=doc_id,
        language=language,
        category=category,
        status=status,
        book=book,
        chapter=chapter,
        article_ref=article_ref,
        title=title,
        body=body,
        page_start=page_start,
        page_end=page_end,
        referenced_articles=refs,
        order_index=order_index,
    )


def _segment_rulebook(
    pages_lines: list[list[tuple[str, bool]]],
    *,
    doc_id: str,
    language: str,
    category: DocumentCategory,
    status: DocumentStatus,
    book: str | None,
) -> list[ParsedSection]:
    sections: list[ParsedSection] = []
    seen_ids: set[str] = set()

    current_chapter: str | None = None
    cur_chapter: str | None = None
    cur_article_ref: str | None = None
    cur_title: str = "Front Matter"
    cur_lines: list[str] = []
    cur_page_start: int | None = None
    cur_page_end: int | None = None

    def flush() -> None:
        nonlocal cur_lines, cur_page_start, cur_page_end
        if not cur_lines or cur_page_start is None or cur_page_end is None:
            cur_lines = []
            cur_page_start = None
            cur_page_end = None
            return
        sections.append(
            _build_section(
                doc_id=doc_id,
                language=language,
                category=category,
                status=status,
                book=book,
                chapter=cur_chapter,
                article_ref=cur_article_ref,
                title=cur_title,
                lines=cur_lines,
                page_start=cur_page_start,
                page_end=cur_page_end,
                order_index=len(sections),
                seen_ids=seen_ids,
            )
        )
        cur_lines = []
        cur_page_start = None
        cur_page_end = None

    for page_num, page_lines in enumerate(pages_lines, start=1):
        for line_text, is_table in page_lines:
            if not is_table and _TOC_LINE_RE.search(line_text):
                continue

            if not is_table and _CHAPTER_RE.match(line_text):
                flush()
                current_chapter = line_text.strip()
                cur_chapter = current_chapter
                cur_article_ref = None
                cur_title = "Front Matter" if not sections else current_chapter
                continue

            if not is_table:
                app_match = _APPENDIX_LINE_RE.match(line_text)
                art_match = None if app_match else _ARTICLE_RE.match(line_text)

                if app_match:
                    raw_ref = app_match.group("ref")
                    rest = (app_match.group("rest") or "").strip()
                    norm_ref = normalize_article_ref(raw_ref)
                    flush()
                    cur_chapter = current_chapter
                    cur_article_ref = norm_ref
                    cur_title = rest if rest else (norm_ref or raw_ref)
                    cur_lines = [line_text]
                    cur_page_start = page_num
                    cur_page_end = page_num
                    continue

                if art_match:
                    raw_ref = art_match.group("ref")
                    rest = (art_match.group("rest") or "").strip()
                    if not _is_non_article_numeric_line(raw_ref, rest):
                        norm_ref = normalize_article_ref(raw_ref)
                        flush()
                        cur_chapter = current_chapter
                        cur_article_ref = norm_ref
                        cur_title = rest if rest else f"Article {norm_ref}"
                        cur_lines = [line_text]
                        cur_page_start = page_num
                        cur_page_end = page_num
                        continue

            if cur_page_start is None:
                cur_page_start = page_num
                cur_chapter = current_chapter
            cur_lines.append(line_text)
            cur_page_end = page_num

    flush()
    return sections


def _is_general_heading(
    line_text: str,
    is_table: bool,
    heading_re: re.Pattern[str],
    max_heading_len: int | None,
) -> bool:
    return (
        not is_table
        and (max_heading_len is None or len(line_text.strip()) <= max_heading_len)
        and bool(heading_re.match(line_text))
    )


def _segment_general_document(
    pages_lines: list[list[tuple[str, bool]]],
    *,
    doc_id: str,
    title: str,
    language: str,
    category: DocumentCategory,
    status: DocumentStatus,
    book: str | None,
    heading_re: re.Pattern[str] = _OTHER_HEADING_RE,
    max_heading_len: int | None = None,
) -> list[ParsedSection]:
    heading_count = sum(
        1
        for page_lines in pages_lines
        for line_text, is_table in page_lines
        if _is_general_heading(line_text, is_table, heading_re, max_heading_len)
    )

    seen_ids: set[str] = set()
    if heading_count < 2:
        all_lines = [line for page_lines in pages_lines for line, _is_table in page_lines]
        if not all_lines:
            return []
        non_empty_pages = [idx for idx, pl in enumerate(pages_lines, start=1) if pl]
        page_start = non_empty_pages[0] if non_empty_pages else 1
        page_end = non_empty_pages[-1] if non_empty_pages else len(pages_lines)
        return [
            _build_section(
                doc_id=doc_id,
                language=language,
                category=category,
                status=status,
                book=book,
                chapter=None,
                article_ref=None,
                title=title,
                lines=all_lines,
                page_start=page_start,
                page_end=page_end,
                order_index=0,
                seen_ids=seen_ids,
            )
        ]

    sections: list[ParsedSection] = []
    cur_title = title
    cur_lines: list[str] = []
    cur_page_start: int | None = None
    cur_page_end: int | None = None

    def flush() -> None:
        nonlocal cur_lines, cur_page_start, cur_page_end
        if not cur_lines or cur_page_start is None or cur_page_end is None:
            cur_lines = []
            cur_page_start = None
            cur_page_end = None
            return
        sections.append(
            _build_section(
                doc_id=doc_id,
                language=language,
                category=category,
                status=status,
                book=book,
                chapter=None,
                article_ref=None,
                title=cur_title,
                lines=cur_lines,
                page_start=cur_page_start,
                page_end=cur_page_end,
                order_index=len(sections),
                seen_ids=seen_ids,
            )
        )
        cur_lines = []
        cur_page_start = None
        cur_page_end = None

    for page_num, page_lines in enumerate(pages_lines, start=1):
        for line_text, is_table in page_lines:
            if _is_general_heading(line_text, is_table, heading_re, max_heading_len):
                flush()
                cur_title = line_text.strip()
                cur_lines = [line_text]
                cur_page_start = page_num
                cur_page_end = page_num
                continue
            if cur_page_start is None:
                cur_page_start = page_num
            cur_lines.append(line_text)
            cur_page_end = page_num

    flush()
    return sections


def parse_pdf_file(
    pdf_path: Path,
    doc_id: str,
    title: str,
    language: str,
    category: DocumentCategory,
    status: DocumentStatus,
    book: str | None = None,
) -> PdfParseResult:
    """Parse a World Archery PDF into structured ParsedSection objects."""
    try:
        doc = pymupdf.open(pdf_path)
    except Exception as exc:
        return PdfParseResult(
            parse_status="error",
            page_count=0,
            sections=[],
            parse_error=str(exc),
        )

    try:
        page_count = len(doc)
        if page_count == 0:
            return PdfParseResult(
                parse_status="scanned_no_text",
                page_count=0,
                sections=[],
            )

        raw_texts = [page.get_text("text") for page in doc]
        clean_total = re.sub(r"\s+", " ", "\n".join(raw_texts)).strip()
        if len(clean_total) < _MIN_TEXT_CHARS:
            return PdfParseResult(
                parse_status="scanned_no_text",
                page_count=page_count,
                sections=[],
            )

        pages_lines = [_extract_page_lines(page) for page in doc]
        pages_lines = _strip_repeated_edge_lines(pages_lines)

        if category == "rulebook":
            sections = _segment_rulebook(
                pages_lines,
                doc_id=doc_id,
                language=language,
                category=category,
                status=status,
                book=book,
            )
        elif category == "rfeta_regulation":
            sections = _segment_general_document(
                pages_lines,
                doc_id=doc_id,
                title=title,
                language=language,
                category=category,
                status=status,
                book=book,
                heading_re=_RFETA_HEADING_RE,
                max_heading_len=120,
            )
        else:
            sections = _segment_general_document(
                pages_lines,
                doc_id=doc_id,
                title=title,
                language=language,
                category=category,
                status=status,
                book=book,
            )

        return PdfParseResult(
            parse_status="parsed",
            page_count=page_count,
            sections=sections,
        )
    except Exception as exc:
        return PdfParseResult(
            parse_status="error",
            page_count=0,
            sections=[],
            parse_error=str(exc),
        )
    finally:
        doc.close()
