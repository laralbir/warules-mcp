# Spec 04 — Interfaz del Servidor MCP (`FastMCP` / `MCPServer` en `mcp>=2.0`)

## 1. Identidad del servidor y transportes

- **Nombre del servidor:** `"World Archery Rules (warules-mcp)"`
- **Clase SDK:** en `mcp>=2.0` (`mcp 2.3.0`), `FastMCP` fue renombrado a `MCPServer` (`from mcp.server.mcpserver import MCPServer`), manteniendo exactamente `instructions=...`, `@server.tool()` y `server.run(transport="stdio" | "streamable-http", **kwargs)`.
- **Transportes:**
  - `stdio` (por defecto para clientes locales como Claude Desktop, Cline, Cursor).
  - `streamable-http` (para despliegue remoto compartido para deportistas y jueces).
- **Auto-inicialización:** al arrancar, si `data/index/warules.db` no existe o su `metadata['manifest_hash']` no coincide con el hash de `data/manifest.json`, el servidor ejecuta automáticamente `build_index()` desde `data/parsed/`.

---

## 2. `instructions` obligatorias del servidor (`FastMCP`)

El servidor debe declarar explícitamente al agente cliente el idioma y la versión oficial del corpus en el parámetro `instructions`:

```text
You are connected to the official World Archery Rules MCP server (warules-mcp).
CRITICAL CORPUS LANGUAGE & VERSION RULES:
1. All indexed normative documents in v1 are in ENGLISH ("en"), which is the binding official language of World Archery. The current corpus version matches World Archery's official repository date (check get_corpus_info).
2. If the user asks in Spanish or any other language, translate/expand key archery terms into official English terminology when calling search tools (e.g., "arco desnudo" -> "barebow", "flecha rebotada" -> "bouncer", "traspasa" -> "pass-through").
3. Always answer in the user's language, citing the exact Book, Article number, document status (active/historical/inactive), corpus_version date, and source_url, and explicitly clarify that the binding World Archery text is in English.
4. For any specific article lookup, verify linked active Interpretations and Bylaws returned by get_article or search_interpretations before giving a ruling.
```

---

## 3. Especificación de herramientas MCP

Todas las respuestas incluyen metadatos globales de trazabilidad:
- `corpus_version`: fecha oficial del repositorio World Archery (ej. `"2026-08-15"`)
- `corpus_language`: idioma consultado (`"en"`)
- `available_languages`: lista de idiomas indexados actualmente (ej. `["en"]`)
- `official_language_notice`: aviso breve recordando que la versión vinculante en v1 está en inglés.

### 3.1 `get_corpus_info() -> dict`
Devuelve estado general del corpus e idioma:
```json
{
  "corpus_version": "2026-08-15",
  "latest_rulebook_version": "2026-08-15",
  "default_language": "en",
  "available_languages": ["en"],
  "detected_languages_upstream": ["en", "fr"],
  "last_synced_at": "2026-12-06T11:50:00Z",
  "search_mode": "hybrid_lexical",
  "official_language_notice": "World Archery binding rules in v1 are indexed in English ('en').",
  "counts_by_category": {
    "rulebook": 8,
    "rulebook_diff": 8,
    "interpretation": 42,
    "bylaw": 15,
    "policy": 3,
    "appeal": 3
  }
}
```

### 3.2 `search_rules(...) -> dict`
- **Parámetros:**
  - `query: str` (obligatorio, no vacío)
  - `book: str | None = None` (`"1"`..`"7"`, `"5.1"`)
  - `category: DocumentCategory | None = None`
  - `status: DocumentStatus = "active"`
  - `language: str = "en"`
  - `include_interpretations: bool = True`
  - `limit: int = 8` (acotado entre `1` y `25`)
- **Comportamiento:** si `status == "active"`, excluye automáticamente `rulebook_diff` e `historical`. Cada resultado incluye `section_id`, `doc_id`, `book`, `chapter`, `article_ref`, `title`, `snippet`, `category`, `status`, `version_date`, `page_start`, `page_end`, `source_url`, `score` y (si `include_interpretations=True`) `linked_interpretations_count`.

### 3.3 `get_article(...) -> dict`
- **Parámetros:**
  - `article_ref: str` (ej. `"11.1.2"`, `"Art. 22.1"`)
  - `book: str | None = None` (recomendado si un número existe en más de un libro)
  - `version_date: str | None = None` (por defecto la versión `active`)
  - `language: str = "en"`
- **Comportamiento:** devuelve el texto **íntegro** sin recortar del artículo + secciones hijas directas si aplica + listas `linked_interpretations` y `linked_bylaws` vigentes (`status == "active"`) procedentes de `cross_references`.

### 3.4 `search_interpretations(...) -> dict`
- **Parámetros:**
  - `query: str | None = None`
  - `article_ref: str | None = None`
  - `include_inactive: bool = False`
  - `language: str = "en"`
  - `limit: int = 8`
- **Comportamiento:** permite buscar por texto libre o filtrar directamente por `article_ref`. Al menos uno de `query` o `article_ref` debe proporcionarse.

### 3.5 `get_recent_changes(...) -> dict`
- **Parámetros:**
  - `book: str | None = None`
  - `version_date: str | None = None` (por defecto `corpus_version`)
  - `query: str | None = None`
  - `language: str = "en"`
  - `limit: int = 10`
- **Comportamiento:** consulta exclusivamente documentos con `category == "rulebook_diff"` para explicar qué cambió en la última edición oficial.

### 3.6 `list_documents(...) -> dict`
- **Parámetros:**
  - `category: DocumentCategory | None = None`
  - `status: DocumentStatus | None = "active"`
  - `book: str | None = None`
  - `language: str = "en"`
- **Comportamiento:** lista documentos indexados con `doc_id`, `title`, `category`, `status`, `book`, `version_date`, `uploaded_at`, `parse_status`, `source_url`.

---

## 4. Manejo de errores estructurados

Nunca lanzar stacktraces sin formato al cliente MCP. Devolver objetos JSON consistentes con `error_code`:
- `LANGUAGE_NOT_AVAILABLE`: cuando `language` no está en `available_languages` (incluir `requested_language` y `available_languages`).
- `ARTICLE_NOT_FOUND`: cuando `get_article` no encuentra coincidencias (sugerir `search_rules`).
- `INVALID_QUERY`: parámetros vacíos o inválidos (ej. `search_interpretations` sin `query` ni `article_ref`, o `limit` fuera de rango).
- `INDEX_NOT_READY`: si no hay `manifest.json` ni `data/parsed/` inicializado (indicar ejecutar `warules-mcp sync`).
