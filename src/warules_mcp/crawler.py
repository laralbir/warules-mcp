"""Async crawler for the World Archery extranet document repository (?dir=47)."""

import hashlib
import re
from pathlib import Path
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup, Tag
from pydantic import BaseModel, Field

DEFAULT_ROOT_DIR_ID = "47"
DEFAULT_BASE_URL = "https://extranet.worldarchery.sport/documents/"

_UPLOADED_RE = re.compile(r"\[Uploaded:\s*([^\]\n]+?)\s*\]")
_DIR_QUERY_RE = re.compile(r"[?&]dir=([^&#]+)")
_LANGUAGE_FOLDER_MAP: dict[str, str] = {
    "en": "en",
    "english": "en",
    "fr": "fr",
    "french": "fr",
    "français": "fr",
    "francais": "fr",
    "es": "es",
    "spanish": "es",
    "español": "es",
    "espanol": "es",
}


class DiscoveredDocument(BaseModel):
    """Metadata for a single document discovered in the extranet tree."""

    doc_id: str
    title: str
    source_url: str
    source_dir_id: str
    source_path: str
    file_ext: str
    uploaded_at: str | None = None
    language: str = "en"


class CrawlResult(BaseModel):
    """Result of recursively crawling the World Archery extranet."""

    documents: list[DiscoveredDocument] = Field(default_factory=list)
    detected_languages_upstream: list[str] = Field(default_factory=list)


def _attr_str(tag: Tag, *names: str) -> str:
    """Return the first non-empty string attribute among candidate names."""
    for name in names:
        val = tag.get(name)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, list) and val:
            joined = " ".join(str(v) for v in val).strip()
            if joined:
                return joined
    return ""


def _detect_folder_language(folder_name: str) -> str | None:
    """Map language folder names ('English', 'French', 'EN', 'FR') to ISO 639-1 codes."""
    return _LANGUAGE_FOLDER_MAP.get(folder_name.strip().lower())


def _infer_language_from_path(source_path: str) -> str:
    """Infer document language from its path segments, defaulting to 'en'."""
    for segment in source_path.split("/"):
        lang = _detect_folder_language(segment)
        if lang is not None:
            return lang
    return "en"


def _extract_file_ext(source_url: str, title: str) -> str:
    """Extract lowercase file extension without leading dot."""
    url_suffix = Path(urlparse(source_url).path).suffix.lstrip(".").lower()
    if url_suffix:
        return url_suffix
    return Path(title).suffix.lstrip(".").lower()


def parse_extranet_page(
    html: str,
    dir_id: str,
    current_path: str,
) -> tuple[list[tuple[str, str]], list[DiscoveredDocument]]:
    """Parse a single extranet directory HTML page into (folders, documents)."""
    soup = BeautifulSoup(html, "html.parser")
    folders: list[tuple[str, str]] = []
    docs: list[DiscoveredDocument] = []
    inferred_lang = _infer_language_from_path(current_path)

    for row in soup.find_all("tr"):
        row_type = _attr_str(row, "type").lower()
        if row_type == "folder":
            ref = _attr_str(row, "ref")
            link = row.find("a", class_="filename") or row.find("a", href=True)
            if not ref and link is not None:
                href = _attr_str(link, "href")
                dir_match = _DIR_QUERY_RE.search(href)
                if dir_match:
                    ref = dir_match.group(1).strip()

            fld_name = _attr_str(row, "fldname", "fldName")
            if not fld_name and link is not None:
                fld_name = link.get_text(strip=True)

            if ref and fld_name:
                folders.append((ref, fld_name))

        elif row_type == "document":
            link = row.find("a", class_="filename") or row.find("a", href=True)
            if link is None:
                continue
            source_url = _attr_str(link, "href")
            if not source_url:
                continue

            title = _attr_str(row, "filename", "fileName") or link.get_text(strip=True)
            if not title:
                title = Path(urlparse(source_url).path).name or "document"

            ref = _attr_str(row, "ref")
            if ref:
                doc_id = f"extranet-{ref}"
            else:
                digest = hashlib.sha256(source_url.encode("utf-8")).hexdigest()[:12]
                doc_id = f"extranet-{digest}"

            row_text = row.get_text(" ", strip=True)
            uploaded_match = _UPLOADED_RE.search(row_text)
            uploaded_at = uploaded_match.group(1).strip() if uploaded_match else None

            docs.append(
                DiscoveredDocument(
                    doc_id=doc_id,
                    title=title,
                    source_url=source_url,
                    source_dir_id=dir_id,
                    source_path=current_path,
                    file_ext=_extract_file_ext(source_url, title),
                    uploaded_at=uploaded_at,
                    language=inferred_lang,
                )
            )

    return folders, docs


async def crawl_extranet(
    root_dir_id: str = DEFAULT_ROOT_DIR_ID,
    base_url: str = DEFAULT_BASE_URL,
    languages: tuple[str, ...] = ("en",),
    client: httpx.AsyncClient | None = None,
) -> CrawlResult:
    """Recursively crawl the extranet repository starting from root_dir_id."""
    allowed_languages = {lang.strip().lower() for lang in languages if lang.strip()}
    visited_dirs: set[str] = set()
    discovered_by_url: dict[str, DiscoveredDocument] = {}
    detected_languages: set[str] = set()

    async def _walk(http_client: httpx.AsyncClient, dir_id: str, path: str, lang: str) -> None:
        if dir_id in visited_dirs:
            return
        visited_dirs.add(dir_id)

        response = await http_client.get(base_url, params={"dir": dir_id})
        response.raise_for_status()

        folders, docs = parse_extranet_page(response.text, dir_id=dir_id, current_path=path)
        for doc in docs:
            normalized_doc = (
                doc if doc.language == lang else doc.model_copy(update={"language": lang})
            )
            detected_languages.add(normalized_doc.language)

            existing = discovered_by_url.get(normalized_doc.source_url)
            if existing is None or len(normalized_doc.source_path) > len(existing.source_path):
                discovered_by_url[normalized_doc.source_url] = normalized_doc

        for sub_dir_id, fld_name in folders:
            folder_lang = _detect_folder_language(fld_name)
            next_lang = lang
            if folder_lang is not None:
                detected_languages.add(folder_lang)
                if folder_lang not in allowed_languages:
                    continue
                next_lang = folder_lang

            next_path = f"{path}/{fld_name}" if path else fld_name
            await _walk(http_client, sub_dir_id, next_path, next_lang)

    if client is not None:
        await _walk(client, root_dir_id, "", "en")
    else:
        async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as owned_client:
            await _walk(owned_client, root_dir_id, "", "en")

    if not detected_languages:
        detected_languages.add("en")

    documents = sorted(discovered_by_url.values(), key=lambda d: d.doc_id)
    return CrawlResult(
        documents=documents,
        detected_languages_upstream=sorted(detected_languages),
    )
