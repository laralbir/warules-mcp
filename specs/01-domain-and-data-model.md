# Spec 01 — Modelo de Dominio, JSON Canónico y Esquema SQLite

## 1. Taxonomía de documentos

### Categorías (`DocumentCategory`)
| Valor (`str`) | Origen en `?dir=47` | Descripción |
| :--- | :--- | :--- |
| `rulebook` | `Rule_Book_versions/<ver>/EN/EN-Book_*_Version.pdf` | Texto oficial de los Libros 1–7 y Libro 5.1 |
| `rulebook_diff` | `Rule_Book_versions/<ver>/EN/*Difference*.pdf` | Documento comparativo de cambios respecto a versión previa |
| `interpretation` | `Interpretations/English/**` | Interpretaciones oficiales del Comité de Reglas / Constitución |
| `bylaw` | `Bylaws/English/**` | Bylaws aprobados entre congresos |
| `policy` | `Policies/*.pdf` | Políticas oficiales (clasificación, elegibilidad, etc.) |
| `appeal` | `Appeals/*.pdf` | Procedimientos y formularios de apelación |
| `form` | Raíz `?dir=47` (`Constitution_and_Rules_Form1.doc`) u otros formularios | Formularios auxiliares / formatos no PDF |

### Estados de vigencia (`DocumentStatus`)
| Valor (`str`) | Regla de asignación | Incluido en búsquedas por defecto |
| :--- | :--- | :--- |
| `active` | Última versión de `rulebook`; interpretaciones activas; bylaws/policies/appeals vigentes | **Sí** |
| `historical` | Versiones anteriores de `Rule_Book_versions` (distintas de la fecha más reciente) | **No** (solo si se solicita) |
| `inactive` | `Inactive_Interpretations_*.pdf` o interpretaciones superadas/derogadas | **No** (solo si se solicita) |
| `reference` | `rulebook_diff` (diferencias entre versiones) y `form` | **No** en `search_rules`; `rulebook_diff` se consulta en `get_recent_changes` |

### Estado de parseo (`ParseStatus`)
- `parsed`: PDF extraído correctamente en secciones.
- `scanned_no_text`: PDF válido sin capa de texto extraíble (requeriría OCR futuro).
- `unsupported_format`: archivo no PDF (p. ej. `.doc`).
- `error`: fallo inesperado durante el parseo (se registra `parse_error`).

---

## 2. Modelos Pydantic v2 (`src/warules_mcp/models.py`)

```python
from typing import Literal
from pydantic import BaseModel, Field

DocumentCategory = Literal[
    "rulebook",
    "rulebook_diff",
    "interpretation",
    "bylaw",
    "policy",
    "appeal",
    "form",
]

DocumentStatus = Literal["active", "historical", "inactive", "reference"]
ParseStatus = Literal["parsed", "scanned_no_text", "unsupported_format", "error"]


class ParsedSection(BaseModel):
    section_id: str                 # Determinista: f"{doc_id}#{index:04d}" o f"{doc_id}#{article_ref}"
    doc_id: str
    language: str = "en"
    category: DocumentCategory
    status: DocumentStatus
    book: str | None = None         # "1".."7" o "5.1" (SIEMPRE str, nunca int)
    chapter: str | None = None      # Ej. "Chapter 11" o título de capítulo
    article_ref: str | None = None  # Normalizado: "11.1.2", "22.1.1.1", "Appendix 1"
    title: str
    body: str                       # Markdown limpio (incluye tablas en Markdown si las hay)
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    referenced_articles: list[str] = Field(default_factory=list)  # Ej. ["11.4.2.1", "22.1"]
    order_index: int = Field(ge=0)


class ParsedDocument(BaseModel):
    schema_version: str = "1.0"
    doc_id: str                     # Ej. "extranet-6021" o slug estable derivado de URL/ref
    title: str
    language: str = "en"            # ISO 639-1 ("en", futuro "es", "fr")
    category: DocumentCategory
    status: DocumentStatus
    book: str | None = None         # "1".."7", "5.1" o None
    version_date: str | None = None # ISO YYYY-MM-DD (ej. "2026-08-15")
    period: str | None = None       # Ej. "2025-2027"
    uploaded_at: str | None = None  # Tal como aparece en extranet o ISO normalizado
    source_dir_id: str              # ID de carpeta extranet donde se descubrió
    source_path: str                # Ruta lógica en extranet, ej. "Rules/Rule_Book_versions/2026-08-15/EN"
    source_url: str
    file_ext: str                   # "pdf", "doc", etc.
    sha256: str | None = None
    parse_status: ParseStatus = "parsed"
    parse_error: str | None = None
    page_count: int = 0
    sections: list[ParsedSection] = Field(default_factory=list)


class ManifestEntry(BaseModel):
    doc_id: str
    title: str
    language: str
    category: DocumentCategory
    status: DocumentStatus
    book: str | None = None
    version_date: str | None = None
    period: str | None = None
    uploaded_at: str | None = None
    source_url: str
    file_ext: str
    sha256: str | None = None
    parsed_path: str | None = None  # Relativo a data/parsed/, ej. "en/rulebook/book-3-2026-08-15.json"
    parse_status: ParseStatus
    section_count: int = 0


class Manifest(BaseModel):
    schema_version: str = "1.0"
    source_root_url: str = "https://extranet.worldarchery.sport/documents/?dir=47"
    corpus_version: str | None = None            # Fecha oficial vigente en World Archery (ej. "2026-08-15")
    latest_rulebook_version: str | None = None   # Coincide con corpus_version
    default_language: str = "en"
    available_languages: list[str] = Field(default_factory=lambda: ["en"])
    detected_languages_upstream: list[str] = Field(default_factory=lambda: ["en"])
    last_synced_at: str | None = None
    documents: list[ManifestEntry] = Field(default_factory=list)
```

---

## 3. Formato de persistencia en Git (`data/`)

- **`data/manifest.json`:** índice maestro de todos los documentos rastreados en `?dir=47`. Ordenado por `doc_id` ascendente.
- **`data/parsed/<language>/<category>/<slug>.json`:** un archivo JSON por documento parseado (`ParsedDocument`), con `sections` ordenadas por `order_index`.
- **Reglas obligatorias de serialización determinista (`src/warules_mcp/storage.py`):**
  ```python
  json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
  ```
  Esto garantiza que re-parsear un documento idéntico produce **0 líneas de diff** en Git.

---

## 4. Esquema SQLite (`data/index/warules.db`)

El archivo `warules.db` se construye íntegramente desde `data/manifest.json` + `data/parsed/**/*.json`.

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- Claves obligatorias en metadata:
-- 'corpus_version', 'manifest_hash', 'default_language',
-- 'available_languages', 'detected_languages_upstream', 'last_synced_at', 'search_mode'

CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    language TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    book TEXT,
    version_date TEXT,
    period TEXT,
    uploaded_at TEXT,
    source_url TEXT NOT NULL,
    parsed_path TEXT,
    parse_status TEXT NOT NULL,
    sha256 TEXT
);

CREATE INDEX IF NOT EXISTS idx_documents_filter
    ON documents(language, category, status, book, version_date);

CREATE TABLE IF NOT EXISTS sections (
    rowid INTEGER PRIMARY KEY AUTOINCREMENT,
    section_id TEXT UNIQUE NOT NULL,
    doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    language TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    book TEXT,
    chapter TEXT,
    article_ref TEXT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    page_start INTEGER NOT NULL,
    page_end INTEGER NOT NULL,
    order_index INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sections_lookup
    ON sections(language, status, book, article_ref);

CREATE TABLE IF NOT EXISTS cross_references (
    source_section_id TEXT NOT NULL REFERENCES sections(section_id) ON DELETE CASCADE,
    target_article_ref TEXT NOT NULL,
    target_book TEXT,
    relation_type TEXT NOT NULL, -- "interprets" | "amends_or_cites"
    PRIMARY KEY (source_section_id, target_article_ref, relation_type)
);

CREATE INDEX IF NOT EXISTS idx_cross_refs_target
    ON cross_references(target_article_ref, target_book);

-- Índice FTS5 para BM25 (Capa 2)
CREATE VIRTUAL TABLE IF NOT EXISTS sections_fts USING fts5(
    section_id UNINDEXED,
    article_ref,
    title,
    body,
    book UNINDEXED,
    language UNINDEXED,
    category UNINDEXED,
    status UNINDEXED,
    tokenize = 'porter unicode61'
);
```

### Tabla opcional para Capa 3 (`WARULES_SEMANTIC=1` + `sqlite-vec`)
Cuando el extra `[semantic]` está habilitado:
```sql
CREATE VIRTUAL TABLE IF NOT EXISTS section_embeddings USING vec0(
    section_rowid INTEGER PRIMARY KEY,
    embedding float[768]
);
```
*(La dimensión exacta se guarda en `metadata['embedding_dim']` para soportar distintos modelos de embeddings).*

---

## 5. Normalización de referencias de artículos

La función `normalize_article_ref(raw: str) -> str | None` en `models.py` debe unificar formatos encontrados en los documentos:
- `"Art. 11.4.2.1."` → `"11.4.2.1"`
- `"Article 22.1.1"` → `"22.1.1"`
- `"11.1.2"` → `"11.1.2"`
- `"Book 3, 11.1.2"` → `book="3", article_ref="11.1.2"` (vía helper `parse_book_and_article`)
- `"Book 5.1, Art. 3.2"` → `book="5.1", article_ref="3.2"`
- Quitar puntos finales sobrantes (`"11.4.2.1."` → `"11.4.2.1"`).
