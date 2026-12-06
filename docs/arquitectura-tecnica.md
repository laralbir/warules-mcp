# Arquitectura Técnica (`warules-mcp`)

Este documento describe la arquitectura, decisiones de diseño, persistencia en Git, estrategia de búsqueda híbrida, versionado oficial y soporte multi-idioma de **`warules-mcp`**.

---

## 1. Visión general de la arquitectura

El sistema se divide en dos flujos desacoplados que se comunican mediante archivos JSON canónicos versionados en Git (`data/parsed/` + `data/manifest.json`):

```mermaid
flowchart LR
    WA["World Archery Extranet (?dir=47)"] -->|"1. Crawl & Sync incremental"| RAW["data/raw/ (PDFs caché local)"]
    RAW -->|"2. Clasificador + PyMuPDF"| PARSED["data/parsed/ + data/manifest.json (En Git)"]
    PARSED -->|"3. build-index"| DB["data/index/warules.db (SQLite FTS5 + vec0 opcional)"]
    DB -->|"4. Consultas MCP"| MCP["Servidor FastMCP (stdio / streamable-http)"]
    MCP -->|"5. Respuesta citada + idioma + corpus_version"| CLIENT["Agente / Cliente MCP (Cline, Claude, etc.)"]
```

---

## 2. Decisiones clave de arquitectura (ADRs)

### 2.1 Por qué 100% Python (`>=3.11`) frente a Rust
- El mayor reto técnico de `extranet.worldarchery.sport/documents/?dir=47` no es la velocidad del servidor HTTP/MCP, sino **extraer con precisión artículos jerárquicos y tablas complejas** desde decenas de PDFs heterogéneos publicados entre 2003 y 2026.
- Python con **PyMuPDF (`fitz`)** ofrece detección de bloques, cabeceras/pies repetidos y extracción de tablas (`find_tables()`) listas para convertir a Markdown.
- El índice SQLite FTS5 en C responde en **< 20–50 ms** incluso con todo el historial de `?dir=47`.
- Como `data/index/warules.db` está completamente desacoplado de la ingesta, en el futuro podría añadirse un servidor lector en **Rust** (`rmcp` + `rusqlite`) sobre la misma base SQLite sin rehacer el pipeline.

### 2.2 Por qué Búsqueda Híbrida Estructurada en 3 capas (en lugar de RAG clásico o solo BM25)

Un RAG vectorial clásico con *chunks* de tamaño fijo rompe artículos, parte tablas de distancias/dianas y suele fallar cuando un juez busca referencias exactas como `11.4.2.1` o `Book 5.1`. Por eso usamos un pipeline de **3 capas**:

```mermaid
flowchart TD
    Q["Consulta del agente MCP"] --> C1{"¿Contiene book / article_ref?"}
    C1 -->|"Sí"| L1["Capa 1: Lookup SQL Exacto + Cross-Refs activas"]
    C1 -->|"No / Complementar"| L2["Capa 2: BM25 SQLite FTS5 + Glosario ES↔EN"]
    L2 --> C3{"¿WARULES_SEMANTIC=1 y sqlite-vec?"}
    C3 -->|"No (defecto)"| OUT["Ranking final + metadata (hybrid_lexical)"]
    C3 -->|"Sí"| L3["Capa 3: Vector Search (vec0) + Fusión RRF (k=60)"]
    L1 --> OUT
    L3 --> OUT
```

1. **Capa 1 — Lookup estructural exacto:** localiza el artículo íntegro sin recortes y consulta `cross_references` para adjuntar automáticamente las **interpretaciones** y **bylaws** vigentes que lo afectan.
2. **Capa 2 — BM25 (`SQLite FTS5`):** usa el tokenizador `porter unicode61`, pesos por columna (`article_ref` 5.0 > `title` 3.0 > `body` 1.0), sanitización de caracteres especiales y un glosario ES↔EN de términos de tiro con arco (`arco desnudo` ↔ `barebow`, `flecha rebotada` ↔ `bouncer`, `traspasa` ↔ `pass-through`, etc.). Funciona **100% offline y sin API keys**.
3. **Capa 3 — Semántica opcional (`WARULES_SEMANTIC=1`):** combina similitud coseno con `sqlite-vec` mediante **Reciprocal Rank Fusion (`RRF`, `k=60`)**. Si no está activada, degrada limpiamente a Capas 1+2.

### 2.3 Versionado de la documentación por fecha de World Archery
- La versión oficial de la documentación (`corpus_version`) es **siempre la fecha publicada por el repositorio oficial de World Archery** en `Rule_Book_versions/<YYYY-MM-DD>` (por ejemplo, `2026-08-15`).
- Además, cada documento individual guarda su `version_date` (si aparece en carpeta/nombre) y su `uploaded_at` (`[Uploaded: YYYY-MM-DD HH:MM]`).
- Esta fecha se almacena en `data/manifest.json`, en `metadata['corpus_version']` de SQLite y se devuelve en `get_corpus_info()` y en las respuestas MCP.

### 2.4 Persistencia en Git vs. archivos locales regenerables
| Artefacto | ¿En Git? | Motivo |
| :--- | :---: | :--- |
| `data/manifest.json` | **Sí** | Inventario oficial, hashes SHA-256 y `corpus_version` |
| `data/parsed/<lang>/<cat>/*.json` | **Sí** | JSON determinista (`sort_keys=True`, `indent=2`): permite revisar en `git diff` exactamente qué artículos cambió World Archery |
| `data/raw/` (PDFs originales) | **No** | Evita binarios pesados en el historial Git; se descargan bajo demanda en `sync` |
| `data/index/warules.db` | **No** | Binario regenerable en segundos desde `data/parsed/` con `warules-mcp build-index` (y auto-regenerado al arrancar `serve` si falta o cambió `manifest_hash`) |

### 2.5 Estrategia de idioma (`v1` inglés → futuro multi-idioma)
- **v1 (`en`):** indexa el texto oficial vinculante en inglés. El servidor informa explícitamente al agente vía `instructions` de `FastMCP`, `get_corpus_info()` y metadatos de respuesta.
- **Extensibilidad:** el crawler detecta otros idiomas disponibles en la extranet (como `French`), y todas las tablas SQLite, rutas `data/parsed/<lang>/` y herramientas MCP aceptan `language: str = "en"`. Si se pide un idioma aún no indexado, el servidor responde con `LANGUAGE_NOT_AVAILABLE` indicando `available_languages`.

---

## 3. Módulos del paquete (`src/warules_mcp/`)

- `models.py`: esquemas Pydantic v2 (`ParsedDocument`, `ParsedSection`, `ManifestEntry`, `Manifest`) y normalizador de referencias (`book` siempre `str` para soportar `"5.1"`).
- `storage.py`: lectura/escritura JSON determinista y cálculo de `manifest_hash`.
- `crawler.py`: recorrido HTML recursivo de `?dir=47` con deduplicación por `source_url`.
- `classifier.py`: mapeo a categorías (`rulebook`, `rulebook_diff`, `interpretation`, `bylaw`, `policy`, `appeal`, `form`), vigencias (`active`, `historical`, `inactive`, `reference`) y cálculo de `corpus_version`.
- `pdf_parser.py`: extracción PyMuPDF con limpieza de pies/cabeceras, tablas en Markdown y detección de PDFs escaneados (`scanned_no_text`).
- `cross_refs.py`: detección de referencias cruzadas entre documentos.
- `sync.py`: sincronización incremental contra `?dir=47`.
- `index_builder.py`: construcción atómica de `data/index/warules.db`.
- `search.py` y `semantic.py`: motor de búsqueda híbrida 3 capas + glosario ES↔EN + RRF.
- `server.py` y `cli.py`: servidor `FastMCP` (`stdio` / `streamable-http`) y CLI `warules-mcp`.

---

## 4. Despliegue

### Uso local (`stdio`)
Ideal para Claude Desktop, Cline o Cursor conectados en la máquina del usuario:
```bash
warules-mcp serve --transport stdio
```

### Uso remoto compartido (`streamable-http`)
Recomendado para que un club, federación o colectivo de jueces consulte desde cualquier cliente MCP sin instalar Python:
```bash
warules-mcp serve --transport streamable-http --host 0.0.0.0 --port 8000
```
Antes de arrancar en contenedor (Cloud Run, Fly.io, Railway), basta incluir `data/manifest.json` + `data/parsed/` (o ejecutar `warules-mcp build-index` durante el *build* de la imagen Docker).

### Web estática complementaria en GitHub Pages (`Fase 2`)
GitHub Pages (`https://laralbir.github.io/warules-mcp`) sirve contenido estático (`GET`) y **no** puede alojar un endpoint MCP `streamable-http` (`POST` JSON-RPC). Sin embargo, el mismo repositorio puede publicar automáticamente vía GitHub Actions un **buscador web 100% cliente** usando `@sqlite.org/sqlite-wasm` (SQLite con FTS5 en WebAssembly) sobre el archivo estático exportado por `warules-mcp export-web` (ver [specs/06-github-pages-web.md](../specs/06-github-pages-web.md)).
