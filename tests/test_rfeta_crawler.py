"""Tests for the RFETA Spanish interpretations crawler."""

from __future__ import annotations

import httpx
import pytest
import respx

from warules_mcp.rfeta_crawler import (
    DEFAULT_RFETA_BASE_URL,
    DEFAULT_RFETA_INTERP_PATH,
    DEFAULT_RFETA_REGULATION_PATHS,
    crawl_rfeta_interpretations,
    crawl_rfeta_regulations,
    extract_rfeta_concept,
    parse_rfeta_date,
)


def _docman_page(
    *rows: str,
    folder_links: list[str] | None = None,
    page_links: list[str] | None = None,
) -> str:
    folders = "".join(
        f'<a class="koowa_header__title_link" href="{href}">Carpeta</a>'
        for href in (folder_links or [])
    )
    pages = "".join(
        f'<div class="k-pagination"><a href="{href}">2</a></div>'
        for href in (page_links or [])
    )
    return (
        "<html><body>"
        '<div class="k-ui-ltr k-ui-namespace com_docman">'
        f"{folders}"
        f"<table>{''.join(rows)}</table>"
        f"{pages}"
        "</div>"
        "</body></html>"
    )


def _docman_row(
    *,
    data_id: str,
    data_title: str,
    href: str,
    date_text: str,
    filename_attr: str | None = None,
    mime_type: str = "application/pdf",
) -> str:
    title_attr = filename_attr or f"{data_title}.pdf"
    return (
        '<tr class="docman_item">'
        '<td class="k-table-data--toggle"></td>'
        "<td>"
        f'<a class="docman_track_download" data-id="{data_id}" data-title="{data_title}" '
        f'href="{href}" title="{title_attr}" type="{mime_type}">'
        f'<span itemprop="name">{data_title}</span>'
        "</a>"
        "</td>"
        f'<td class="koowa_table__dates">{date_text}</td>'
        "</tr>"
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10 Dic 2024", "2024-12-10"),
        ("01 Nov 2004", "2004-11-01"),
        ("15 Ene 2023", "2023-01-15"),
        ("03 Ago 2021", "2021-08-03"),
        ("09 Set 2020", "2020-09-09"),
        ("", None),
        ("Fecha desconocida", None),
    ],
)
def test_parse_rfeta_date(raw: str, expected: str | None) -> None:
    assert parse_rfeta_date(raw) == expected


def test_extract_rfeta_concept_single_and_multiline() -> None:
    single = (
        "Fechas:\nOriginal: 15/12/2023\n"
        "Concepto:\n     CAMUFLAJE\n\n"
        "Número:\n   23 DEC 06\n"
    )
    assert extract_rfeta_concept(single) == "CAMUFLAJE"

    multiline = (
        "Fechas:\nOriginal: 15-10-24\n"
        "Concepto:\n   AMORTIGUADOR DE\nVIBRACIONES PIONEER   \n\n"
        "Número:\n   24 OCT 01\n"
        "Artículos concernidos en el original\n 11.4.6.1"
    )
    assert extract_rfeta_concept(multiline) == "AMORTIGUADOR DE VIBRACIONES PIONEER"
    assert extract_rfeta_concept("Sin encabezado de concepto") is None


@pytest.mark.asyncio
async def test_crawl_rfeta_interpretations_traverses_folders_dedupes_and_classifies() -> None:
    root_url = f"{DEFAULT_RFETA_BASE_URL}{DEFAULT_RFETA_INTERP_PATH}"
    y2024_path = f"{DEFAULT_RFETA_INTERP_PATH}/ano-2024"
    y2023_path = f"{DEFAULT_RFETA_INTERP_PATH}/ano-2023"
    y2023_page2 = f"{y2023_path}?start=20"

    root_html = _docman_page(
        _docman_row(
            data_id="1937",
            data_title="Informe interpretaciones oficiales WA (22-11-2024)",
            href=f"{DEFAULT_RFETA_INTERP_PATH}/1937-informe/file",
            date_text="22 Nov 2024",
        ),
        folder_links=[y2024_path, y2023_path, "/normativas-reglamentos/reglas-de-tiro/bylaws"],
    )
    y2024_html = _docman_page(
        _docman_row(
            data_id="1934",
            data_title="24 FEB 01",
            href=f"{y2024_path}/1934-24-feb-01/file",
            date_text="10 Dic 2024",
        ),
        _docman_row(
            data_id="1934",
            data_title="24 FEB 01",
            href=f"{y2024_path}/1934-24-feb-01/file",
            date_text="10 Dic 2024",
        ),
    )
    y2023_html = _docman_page(
        _docman_row(
            data_id="1792",
            data_title="23 DEC 06",
            href=f"{y2023_path}/1792-23-dec-06/file",
            date_text="",
        ),
        page_links=[y2023_page2],
    )
    y2023_p2_html = _docman_page(
        _docman_row(
            data_id="1602",
            data_title="23 JAN 01 - Legacy form",
            href=f"{y2023_path}/1602-form/file",
            date_text="15 Ene 2023",
            filename_attr="23-JAN-01.doc",
            mime_type="application/msword",
        )
    )

    with respx.mock() as mock:
        mock.get(root_url).mock(return_value=httpx.Response(200, text=root_html))
        mock.get(f"{DEFAULT_RFETA_BASE_URL}{y2024_path}").mock(
            return_value=httpx.Response(200, text=y2024_html)
        )
        mock.get(f"{DEFAULT_RFETA_BASE_URL}{y2023_page2}").mock(
            return_value=httpx.Response(200, text=y2023_p2_html)
        )
        mock.get(f"{DEFAULT_RFETA_BASE_URL}{y2023_path}").mock(
            return_value=httpx.Response(200, text=y2023_html)
        )

        items = await crawl_rfeta_interpretations()

    assert len(items) == 4
    by_id = {item.discovered.doc_id: item for item in items}
    assert set(by_id.keys()) == {"rfeta-1937", "rfeta-1934", "rfeta-1792", "rfeta-1602"}

    informe = by_id["rfeta-1937"]
    assert informe.language == "es"
    assert informe.category == "interpretation"
    assert informe.status == "reference"
    assert informe.version_date == "2024-11-22"

    feb = by_id["rfeta-1934"]
    assert feb.status == "active"
    assert feb.period == "2024"
    assert feb.version_date == "2024-12-10"
    assert feb.discovered.source_dir_id == "rfeta-ano-2024"
    assert feb.discovered.source_path == "RFETA/Reglas_de_Tiro/Interpretaciones/ano-2024"

    dec = by_id["rfeta-1792"]
    assert dec.status == "active"
    assert dec.period == "2023"
    assert dec.version_date == "2023-01-01"

    legacy = by_id["rfeta-1602"]
    assert legacy.parse_status == "unsupported_format"
    assert legacy.discovered.file_ext == "doc"


@pytest.mark.asyncio
async def test_crawl_rfeta_regulations_deduplicates_filename_and_newer_code() -> None:
    norm_path, reg_path, gui_path, jue_path = DEFAULT_RFETA_REGULATION_PATHS

    norm_html = _docman_page(
        _docman_row(
            data_id="1780",
            data_title="2201 Normativa de Campeonatos y Eventos de la RFETA",
            href=f"{norm_path}/1780-campeonatos/file",
            date_text="11 Nov 2026",
            filename_attr="2201 Eventos RFETA 20261111.pdf",
        ),
        _docman_row(
            data_id="1353",
            data_title="1702 Normativa formación Jueces RFETA",
            href=f"{norm_path}/1353-jueces/file",
            date_text="16 Oct 2025",
            filename_attr="Normativa 1702 Jueces 2025.pdf",
        ),
    )
    reg_html = _docman_page(
        _docman_row(
            data_id="2074",
            data_title="Reglamento Comité Nacional de Jueces",
            href=f"{reg_path}/2074-cnj/file",
            date_text="13 Oct 2025",
            filename_attr="Reglamento CNJ 20251013.pdf",
        ),
    )
    gui_html = _docman_page(
        _docman_row(
            data_id="1856",
            data_title="Guía práctica Run-Archery",
            href=f"{gui_path}/1856-run-archery/file",
            date_text="17 Abr 2024",
            filename_attr="RUN-ARCHERY-GUIA.pdf",
        ),
    )
    jue_html = _docman_page(
        _docman_row(
            data_id="1358",
            data_title="1702 Normativa formación Jueces RFETA",
            href=f"{jue_path}/1358-jueces-old/file",
            date_text="11 Oct 2021",
            filename_attr="Normativa jueces 2021.pdf",
        ),
        _docman_row(
            data_id="2077",
            data_title="Reglamento del Comité Nacional de Jueces",
            href=f"{jue_path}/2077-cnj-dup/file",
            date_text="13 Oct 2025",
            filename_attr="Reglamento CNJ 20251013.pdf",
        ),
        _docman_row(
            data_id="1866",
            data_title="Manual Jueces WA 2024",
            href=f"{jue_path}/1866-manual/file",
            date_text="07 May 2024",
            filename_attr="Manual Jueces 2024 v.2.pdf",
        ),
    )

    with respx.mock() as mock:
        mock.get(f"{DEFAULT_RFETA_BASE_URL}{norm_path}").mock(
            return_value=httpx.Response(200, text=norm_html)
        )
        mock.get(f"{DEFAULT_RFETA_BASE_URL}{reg_path}").mock(
            return_value=httpx.Response(200, text=reg_html)
        )
        mock.get(f"{DEFAULT_RFETA_BASE_URL}{gui_path}").mock(
            return_value=httpx.Response(200, text=gui_html)
        )
        mock.get(f"{DEFAULT_RFETA_BASE_URL}{jue_path}").mock(
            return_value=httpx.Response(200, text=jue_html)
        )

        items = await crawl_rfeta_regulations()

    by_id = {item.discovered.doc_id: item for item in items}
    assert set(by_id.keys()) == {
        "rfeta-1780",
        "rfeta-1353",
        "rfeta-2074",
        "rfeta-1856",
        "rfeta-1866",
    }
    assert by_id["rfeta-1780"].category == "rfeta_regulation"
    assert by_id["rfeta-1780"].language == "es"
    assert by_id["rfeta-1780"].status == "active"
    assert by_id["rfeta-1780"].version_date == "2026-11-11"
    assert by_id["rfeta-1353"].version_date == "2025-10-16"
