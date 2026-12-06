"""Async crawlers for Spanish World Archery interpretations and RFETA rules on federarco.es."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from warules_mcp.classifier import ClassifiedDocument
from warules_mcp.crawler import DiscoveredDocument
from warules_mcp.models import DocumentStatus, ParseStatus

DEFAULT_RFETA_BASE_URL = "https://www.federarco.es"
DEFAULT_RFETA_INTERP_PATH = "/normativas-reglamentos/reglas-de-tiro/interpretaciones"
DEFAULT_RFETA_REGULATION_PATHS: tuple[str, ...] = (
    "/normativas-reglamentos/normativas",
    "/normativas-reglamentos/reglamentos",
    "/normativas-reglamentos/guias",
    "/jueces/normativas",
)

_ES_MONTH_MAP: dict[str, int] = {
    "ene": 1,
    "enero": 1,
    "feb": 2,
    "febrero": 2,
    "mar": 3,
    "marzo": 3,
    "abr": 4,
    "abril": 4,
    "may": 5,
    "mayo": 5,
    "jun": 6,
    "junio": 6,
    "jul": 7,
    "julio": 7,
    "ago": 8,
    "agosto": 8,
    "sep": 9,
    "sept": 9,
    "septiembre": 9,
    "set": 9,
    "oct": 10,
    "octubre": 10,
    "nov": 11,
    "noviembre": 11,
    "dic": 12,
    "diciembre": 12,
}

_DATE_DMY_RE = re.compile(r"(?<!\d)(\d{1,2})\s+([A-Za-zÀ-ÿ]+)\s+(\d{4})(?!\d)")
_CONCEPT_RE = re.compile(
    r"Concepto\s*:\s*(.+?)(?=\n\s*(?:N[uú]mero\s*:|Art[ií]culos\s+concernidos|"
    r"Texto\s+de\s+la\s+Interpretaci[oó]n)|$)",
    re.IGNORECASE | re.DOTALL,
)
_YEAR_SLUG_RE = re.compile(r"ano-(\d{4})", re.IGNORECASE)
_CODE_PREFIX_RE = re.compile(r"^(\d{4})\b")


class _RawDocmanItem(NamedTuple):
    doc_id: str
    title: str
    source_url: str
    source_dir_id: str
    source_path: str
    file_ext: str
    uploaded_at: str | None
    folder_slug: str
    normalized_filename: str


def parse_rfeta_date(raw: str | None) -> str | None:
    """Parse Spanish DOCman date strings like '10 Dic 2024' into 'YYYY-MM-DD'."""
    if not raw:
        return None
    cleaned = " ".join(raw.split()).strip()
    if not cleaned:
        return None
    match = _DATE_DMY_RE.search(cleaned)
    if not match:
        return None
    day_str, month_str, year_str = match.groups()
    month = _ES_MONTH_MAP.get(month_str.lower().rstrip("."))
    if month is None:
        return None
    try:
        return date(int(year_str), month, int(day_str)).isoformat()
    except ValueError:
        return None


def extract_rfeta_concept(text: str) -> str | None:
    """Extract the 'Concepto:' value from RFETA Spanish interpretation PDF text."""
    if not text:
        return None
    match = _CONCEPT_RE.search(text.replace("\r\n", "\n"))
    if not match:
        return None
    concept = " ".join(match.group(1).split()).strip()
    return concept or None


def _folder_slug(current_path: str, start_path: str) -> str:
    clean_current = urlparse(current_path).path.rstrip("/")
    clean_start = start_path.rstrip("/")
    if clean_current == clean_start:
        return ""
    prefix = f"{clean_start}/"
    if clean_current.startswith(prefix):
        return clean_current[len(prefix) :].strip("/")
    return clean_current.strip("/")


def _infer_file_ext(title_attr: str | None, mime_type: str | None) -> str:
    if title_attr:
        suffix = Path(title_attr.strip()).suffix.lstrip(".").lower()
        if suffix:
            return suffix
    if mime_type:
        lower = mime_type.lower()
        if "pdf" in lower:
            return "pdf"
        if "word" in lower or "msword" in lower:
            return "doc"
    return "pdf"


def _normalize_target_path(href: str, base_url: str) -> str:
    parsed = urlparse(urljoin(base_url, href))
    if parsed.netloc and parsed.netloc != urlparse(base_url).netloc:
        return ""
    return f"{parsed.path}{'?' + parsed.query if parsed.query else ''}"


async def _crawl_docman_tree(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    start_path: str,
    root_label: str | None = None,
) -> list[_RawDocmanItem]:
    """Recursively crawl a DOCman directory tree and collect raw document items."""
    clean_start = start_path.rstrip("/")
    queue: deque[str] = deque([clean_start])
    visited: set[str] = set()
    items_by_id: dict[str, _RawDocmanItem] = {}

    while queue:
        current_path = queue.popleft()
        if current_path in visited:
            continue
        visited.add(current_path)

        response = await client.get(urljoin(base_url, current_path))
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        container = soup.select_one(".com_docman") or soup

        for anchor in container.find_all("a", href=True):
            target = _normalize_target_path(anchor["href"], base_url)
            if not target:
                continue
            target_path = urlparse(target).path.rstrip("/")
            target_query = urlparse(target).query
            if target_path.endswith("/file"):
                continue
            is_subfolder = target_path.startswith(f"{clean_start}/") and not target_query
            is_pagination = target_path.startswith(clean_start) and (
                "start=" in target_query or "offset=" in target_query
            )
            if (is_subfolder or is_pagination) and target not in visited:
                queue.append(target)

        slug = _folder_slug(current_path, clean_start)
        if root_label is not None:
            source_dir_id = f"rfeta-{slug}" if slug else f"rfeta-{root_label.lower()}"
            source_path = (
                f"RFETA/Reglas_de_Tiro/{root_label}/{slug}"
                if slug
                else f"RFETA/Reglas_de_Tiro/{root_label}"
            )
        else:
            path_part = clean_start.strip("/")
            full_rel = f"{path_part}/{slug}" if slug else path_part
            source_dir_id = f"rfeta-{full_rel.replace('/', '-')}"
            source_path = f"RFETA/{full_rel}"

        for row in container.select("tr.docman_item"):
            link = row.select_one('a.docman_track_download[href$="/file"]')
            if link is None:
                continue
            data_id = str(link.get("data-id") or "").strip()
            href = str(link.get("href") or "").strip()
            if not data_id or not href:
                continue

            doc_id = f"rfeta-{data_id}"
            if doc_id in items_by_id:
                continue

            raw_title = link.get("data-title")
            if isinstance(raw_title, str) and raw_title.strip():
                title = " ".join(raw_title.split())
            else:
                name_el = link.select_one('[itemprop="name"]')
                raw_name = (
                    name_el.get_text(" ", strip=True)
                    if name_el
                    else link.get_text(" ", strip=True)
                )
                title = " ".join(raw_name.split())

            date_el = row.select_one("td.koowa_table__dates")
            uploaded_at = parse_rfeta_date(date_el.get_text(" ", strip=True) if date_el else None)
            title_attr = link.get("title") if isinstance(link.get("title"), str) else None
            mime_attr = link.get("type") if isinstance(link.get("type"), str) else None
            file_ext = _infer_file_ext(title_attr, mime_attr)
            normalized_filename = title_attr.strip().lower() if title_attr else ""

            items_by_id[doc_id] = _RawDocmanItem(
                doc_id=doc_id,
                title=title or doc_id,
                source_url=urljoin(base_url, href),
                source_dir_id=source_dir_id,
                source_path=source_path,
                file_ext=file_ext,
                uploaded_at=uploaded_at,
                folder_slug=slug,
                normalized_filename=normalized_filename,
            )

    return list(items_by_id.values())


async def _crawl_interpretations_with_client(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    start_path: str,
) -> list[ClassifiedDocument]:
    raw_items = await _crawl_docman_tree(
        client,
        base_url=base_url,
        start_path=start_path,
        root_label="Interpretaciones",
    )
    results: list[ClassifiedDocument] = []
    for raw in raw_items:
        year_match = _YEAR_SLUG_RE.search(raw.folder_slug)
        folder_year = year_match.group(1) if year_match else None
        year_str = folder_year or (raw.uploaded_at[:4] if raw.uploaded_at else None)
        title_lower = raw.title.lower()
        is_reference = any(kw in title_lower for kw in ("informe", "indice", "índice"))
        status: DocumentStatus = "reference" if is_reference else "active"
        version_date = raw.uploaded_at or (f"{year_str}-01-01" if year_str else None)
        parse_status: ParseStatus = (
            "parsed" if raw.file_ext == "pdf" else "unsupported_format"
        )
        discovered = DiscoveredDocument(
            doc_id=raw.doc_id,
            title=raw.title,
            source_url=raw.source_url,
            source_dir_id=raw.source_dir_id,
            source_path=raw.source_path,
            file_ext=raw.file_ext,
            uploaded_at=raw.uploaded_at,
            language="es",
        )
        results.append(
            ClassifiedDocument(
                discovered=discovered,
                language="es",
                category="interpretation",
                status=status,
                book=None,
                version_date=version_date,
                period=year_str,
                parse_status=parse_status,
            )
        )

    return sorted(
        results,
        key=lambda item: (item.discovered.source_path, item.discovered.doc_id),
    )


async def _crawl_regulations_with_client(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    paths: Sequence[str],
) -> list[ClassifiedDocument]:
    kept_by_id: dict[str, _RawDocmanItem] = {}
    seen_filenames: set[str] = set()
    code_to_doc_id: dict[str, str] = {}

    for start_path in paths:
        raw_items = await _crawl_docman_tree(
            client,
            base_url=base_url,
            start_path=start_path,
            root_label=None,
        )
        for raw in raw_items:
            if raw.doc_id in kept_by_id:
                continue
            if raw.normalized_filename and raw.normalized_filename in seen_filenames:
                continue

            code_match = _CODE_PREFIX_RE.match(raw.title)
            if code_match:
                code = code_match.group(1)
                existing_id = code_to_doc_id.get(code)
                if existing_id is not None:
                    existing = kept_by_id[existing_id]
                    if (raw.uploaded_at or "") <= (existing.uploaded_at or ""):
                        continue
                    del kept_by_id[existing_id]
                    if existing.normalized_filename:
                        seen_filenames.discard(existing.normalized_filename)
                code_to_doc_id[code] = raw.doc_id

            kept_by_id[raw.doc_id] = raw
            if raw.normalized_filename:
                seen_filenames.add(raw.normalized_filename)

    results: list[ClassifiedDocument] = []
    for raw in kept_by_id.values():
        parse_status: ParseStatus = (
            "parsed" if raw.file_ext == "pdf" else "unsupported_format"
        )
        period = raw.uploaded_at[:4] if raw.uploaded_at else None
        discovered = DiscoveredDocument(
            doc_id=raw.doc_id,
            title=raw.title,
            source_url=raw.source_url,
            source_dir_id=raw.source_dir_id,
            source_path=raw.source_path,
            file_ext=raw.file_ext,
            uploaded_at=raw.uploaded_at,
            language="es",
        )
        results.append(
            ClassifiedDocument(
                discovered=discovered,
                language="es",
                category="rfeta_regulation",
                status="active",
                book=None,
                version_date=raw.uploaded_at,
                period=period,
                parse_status=parse_status,
            )
        )

    return sorted(
        results,
        key=lambda item: (item.discovered.source_path, item.discovered.doc_id),
    )


async def crawl_rfeta_interpretations(
    base_url: str = DEFAULT_RFETA_BASE_URL,
    start_path: str = DEFAULT_RFETA_INTERP_PATH,
    client: httpx.AsyncClient | None = None,
) -> list[ClassifiedDocument]:
    """Recursively crawl RFETA DOCman pages for Spanish WA interpretation PDFs."""
    if client is not None:
        return await _crawl_interpretations_with_client(
            client, base_url=base_url, start_path=start_path
        )

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=30.0,
        headers={"User-Agent": "Mozilla/5.0 (compatible; warules-mcp/0.1)"},
    ) as owned_client:
        return await _crawl_interpretations_with_client(
            owned_client, base_url=base_url, start_path=start_path
        )


async def crawl_rfeta_regulations(
    base_url: str = DEFAULT_RFETA_BASE_URL,
    paths: Sequence[str] = DEFAULT_RFETA_REGULATION_PATHS,
    client: httpx.AsyncClient | None = None,
) -> list[ClassifiedDocument]:
    """Crawl RFETA national normativas, reglamentos, guías, and jueces PDFs."""
    if client is not None:
        return await _crawl_regulations_with_client(
            client, base_url=base_url, paths=paths
        )

    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=30.0,
        headers={"User-Agent": "Mozilla/5.0 (compatible; warules-mcp/0.1)"},
    ) as owned_client:
        return await _crawl_regulations_with_client(
            owned_client, base_url=base_url, paths=paths
        )
