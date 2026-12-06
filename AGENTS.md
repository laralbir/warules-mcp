# AGENTS.md — Guía Maestra SDD + TDD para `warules-mcp` (Cline / Qwen)

> **Propósito de este archivo:** Este es el documento raíz y autocontenido para que **Cline** (y otros agentes como **Qwen**) diseñen, especifiquen, implementen, prueben y documenten desde cero el proyecto **`warules-mcp`** siguiendo estrictamente **SDD (Spec-Driven Development)** y **TDD (Test-Driven Development)**.

---

## 1. Identidad del proyecto y fuentes oficiales

- **Nombre del repositorio / paquete:** `warules-mcp`
- **Repositorio GitHub:** `https://github.com/laralbir/warules-mcp`
- **Paquete Python:** `src/warules_mcp/` (entrypoint CLI: `warules-mcp = "warules_mcp.cli:main"`)
- **Audiencia final:** deportistas, jueces y entrenadores de tiro con arco que consultan dudas reglamentarias e interpretaciones oficiales mediante clientes MCP.
- **Fuente documental oficial (alcance completo):**
  - Árbol completo de `Rules` en la extranet de World Archery: `https://extranet.worldarchery.sport/documents/?dir=47`
  - Referencia web pública (solo referencia visual): `https://www.worldarchery.sport/rulebook`

### Inventario verificado de `?dir=47`
1. **`Rule_Book_versions` (`?dir=761`):** carpetas fechadas (`2022-09-01`, `2024-01-15`, `2026-01-27`, `2026-03-13`, `2026-08-15`, etc.). Cada versión en `EN/` incluye los **Libros 1–7**, **Book 5.1 (Para Archery Classification Rules and Regulations)** y los PDFs de **`Differences`**.
2. **`Interpretations` (`?dir=48`):** carpeta `English` (`?dir=61`) con bienios `2003-2005` hasta `2025-2027` + `Inactive_Interpretations_2022-08-15.pdf`. También existe carpeta `French` (`?dir=60`).
3. **`Bylaws` (`?dir=64`):** carpeta `English` (`?dir=66`) con bienios `2003-2005` hasta `2023-2025` (incluye **subcarpetas anidadas** en `2021-2023` y `2023-2025`). También existe `French` (`?dir=65`).
4. **`Policies` (`?dir=1003`):** políticas oficiales en PDF (*Classifier policy*, *Eligibility rules*, etc.).
5. **`Appeals` (`?dir=77`):** procedimientos de apelación (Organisers, Jury Members, Appeal Form).
6. **Raíz (`?dir=47`):** contiene `Constitution_and_Rules_Form1.doc` (formato `.doc` antiguo).

---

## 2. Regla de versionado de la documentación (OBLIGATORIA)

- **La versión de la documentación/corpus (`corpus_version`) es SIEMPRE la fecha que indica el repositorio oficial de World Archery:**
  - Específicamente, la fecha `YYYY-MM-DD` de la carpeta vigente más reciente en `Rule_Book_versions` (actualmente `2026-08-15`), más las fechas propias de cada documento (`version_date` y `uploaded_at` extraído de `[Uploaded: YYYY-MM-DD HH:MM]`).
  - No inventar números de versión semánticos paralelos para el contenido normativo: el código del servidor MCP tiene su versión de software (`__version__ = "0.1.0"`), pero **la versión de la documentación es la fecha de World Archery** (`corpus_version`, p. ej. `"2026-08-15"`).
- Esta `corpus_version` debe persistirse en:
  1. `data/manifest.json` (`latest_rulebook_version` / `corpus_version`).
  2. La tabla `metadata` de SQLite (`metadata['corpus_version']`).
  3. La herramienta MCP `get_corpus_info()` y los metadatos de respuesta de las herramientas de consulta.
  4. Las cabeceras/notas de versión de `/docs` cada vez que se sincronice una nueva edición oficial.

---

## 3. Reglas de idioma (código, docs y corpus v1 → multi-idioma)

- **Idioma de documentación, specs y mensajes al usuario del repo:** **español** (`README.md`, `AGENTS.md`, `specs/*.md`, `docs/*.md`).
- **Idioma del código fuente:** **inglés** (nombres de módulos, clases, funciones, campos Pydantic, columnas SQLite, nombres de herramientas MCP, tests).
- **Idioma del corpus normativo:**
  - **En v1:** se indexa únicamente el corpus oficial vinculante en **inglés (`en`)**.
  - **Comunicación obligatoria al agente cliente MCP:** el servidor MCP DEBE avisar explícitamente al agente (vía `instructions` de `FastMCP`, `get_corpus_info()` y metadatos `corpus_language` + `available_languages` en respuestas) de que:
    1. La documentación indexada actualmente está en **inglés (`en`)** (versión oficial vinculante de World Archery).
    2. Si el usuario pregunta en español u otro idioma, el agente debe traducir/expandir los términos clave al inglés técnico al invocar las herramientas de búsqueda y responder al usuario en su idioma citando artículo/libro/vigencia y aclarando que la fuente oficial está en inglés.
  - **Preparación para multi-idioma futuro:** todas las entidades (`ParsedDocument`, `ParsedSection`, tablas SQLite, rutas `data/parsed/<lang>/...` y parámetros de herramientas MCP `language: str = "en"`) deben diseñarse desde el día 1 para soportar múltiples idiomas (`"en"`, `"es"`, `"fr"`...). El crawler debe detectar carpetas de otros idiomas (p. ej. `French`) en `manifest.detected_languages_upstream` aunque en v1 solo ingiera `en`.

---

## 4. Metodología obligatoria: SDD + TDD

Cline / Qwen deben trabajar **estrictamente en este orden**, sin saltarse fases:

### Fase A — SDD (Spec-Driven Development) primero
1. La suite de especificaciones en `specs/` y las reglas en `.clinerules/` **ya están creadas** como fuente de verdad:
   - [specs/00-overview.md](specs/00-overview.md) — Visión, alcance de `?dir=47`, versionado por fecha World Archery y ADRs.
   - [specs/01-domain-and-data-model.md](specs/01-domain-and-data-model.md) — Taxonomía, esquemas Pydantic v2, formato JSON canónico y DDL SQLite.
   - [specs/02-sync-and-parsing.md](specs/02-sync-and-parsing.md) — Crawler recursivo HTML, reglas de clasificación, parser PDF PyMuPDF y CLI `sync` / `build-index`.
   - [specs/03-search-and-retrieval.md](specs/03-search-and-retrieval.md) — Búsqueda híbrida en 3 capas, glosario ES↔EN, cross-refs y RRF.
   - [specs/04-mcp-interface.md](specs/04-mcp-interface.md) — Contrato `FastMCP`, `instructions`, herramientas, respuestas y errores estructurados.
   - [specs/05-tdd-test-plan.md](specs/05-tdd-test-plan.md) — Plan de pruebas unitarias, integración, contrato MCP, determinismo Git y evaluación ES/EN.
   - [specs/06-github-pages-web.md](specs/06-github-pages-web.md) — Fase 2: buscador web estático en GitHub Pages con `@sqlite.org/sqlite-wasm`.
   - [specs/tasks.md](specs/tasks.md) — Backlog atómico ordenado (`T01`–`T17`).
2. **Regla SDD:** antes de escribir cualquier módulo en `src/warules_mcp/`, lee las specs indicadas en la tarea. Si durante la implementación surge un requisito o detalle no cubierto, **actualiza primero la spec correspondiente** antes de cambiar el código.

### Fase B — TDD (Test-Driven Development) estricto
Para **cada tarea** de `specs/tasks.md`:
1. **Trabaja una única tarea cada vez** (contexto limpio para Cline y Qwen).
2. **RED:** escribe primero los tests en `tests/` según `specs/05-tdd-test-plan.md` y ejecuta `pytest <test_file>` verificando que fallan.
3. **GREEN:** escribe en `src/warules_mcp/` el código mínimo y limpio que hace pasar los tests.
4. **REFACTOR:** elimina duplicación, mantén funciones cortas con docstrings y vuelve a ejecutar `pytest`.
5. **Prohibido hacer red real en tests:** usa `respx` y fixtures HTML/PDF locales en `tests/fixtures/`. Nunca lances peticiones reales a `worldarchery.sport` dentro de `pytest`.
6. **Cierre obligatorio de tarea:**
   - `pytest` (toda la suite en verde)
   - `ruff check src tests` (cero errores)
   - Actualizar `[x]` en `specs/tasks.md` y actualizar `/docs` si cambió cualquier contrato público.

---

## 5. Decisiones de arquitectura cerradas (ADRs)

### ADR-001 — Stack: 100% Python (`>=3.11`) frente a Rust
- **Decisión:** Implementar **todo** en Python `>=3.11`:
  - `mcp>=1.0.0` (`FastMCP`, transportes `stdio` y `streamable-http`)
  - `httpx>=0.27.0` + `beautifulsoup4>=4.12.0`
  - `pymupdf>=1.24.0` (`fitz`)
  - `pydantic>=2.7.0`
  - `sqlite3` estándar con `FTS5`
  - Extra opcional `[semantic]`: `sqlite-vec>=0.1.6` + proveedor de embeddings enchufable
  - Extra `[dev]`: `pytest>=8.0.0`, `pytest-asyncio>=0.24.0`, `respx>=0.21.0`, `ruff>=0.6.0`
- **Por qué:** el desafío real de `?dir=47` es extraer texto, jerarquías de artículos y tablas complejas desde PDFs heterogéneos (2003–2026). Python con `PyMuPDF` es muy superior a las librerías puras de Rust; además SQLite FTS5 responde en < 20 ms para este tamaño de corpus.
- **Evolución futura:** al desacoplar `data/parsed/` → `data/index/warules.db`, en el futuro se podría añadir un servidor lector en Rust (`rmcp` + `rusqlite`) sobre el mismo `warules.db` sin tocar el pipeline de ingesta.

### ADR-002 — Recuperación: Búsqueda Híbrida Estructurada en 3 capas (vs. RAG puro o solo BM25)
- **No usar RAG clásico de chunks fijos** como mecanismo principal (rompe tablas, pierde la jerarquía Libro/Artículo y falla con referencias numéricas como `11.4.2.1` o `Book 5.1`).
- **Arquitectura en 3 capas (degradación elegante a Capas 1+2 sin APIs externas):**
  1. **Capa 1 — Lookup Estructural Exacto:** consulta SQL directa por `(book, article_ref, category, status, language)` y enriquecimiento automático con las `interpretation` y `bylaw` vigentes vinculadas en `cross_references`.
  2. **Capa 2 — BM25 (`SQLite FTS5`):** base obligatoria offline (< 50 ms) con tokenizador `porter unicode61`, pesos `bm25(sections_fts, 0.0, 5.0, 3.0, 1.0)` (priorizando `article_ref` > `title` > `body`), sanitización de consultas FTS5 y diccionario ligero de expansión ES↔EN (`arco desnudo` ↔ `barebow`, `flecha rebotada` ↔ `bouncer`, `traspasa` ↔ `pass-through`, `cuerda` ↔ `bowstring`, `dactilera` ↔ `tab`, `visor` ↔ `sight`, `estabilizador` ↔ `stabiliser`/`stabilizer`, `fallo de equipo` ↔ `equipment failure`, `desempate` ↔ `shoot-off`, `tarjeta amarilla`/`roja` ↔ `yellow card`/`red card`, `apelación` ↔ `appeal`/`jury`, etc.).
  3. **Capa 3 — Semántica Opcional (`WARULES_SEMANTIC=1`):** `sqlite-vec` + embeddings multilingües fusionados con BM25 vía **Reciprocal Rank Fusion (RRF, `k=60`)**: $\text{score}_{RRF}(d) = \sum \frac{1}{60 + \text{rank}(d)}$. Si no está configurada o falta `sqlite-vec`, degrada silenciosamente a Capas 1+2 indicando `search_mode = "hybrid_lexical"`.

### ADR-003 — Persistencia en Git + Actualización incremental
- **Versionado en Git:**
  - `data/manifest.json`
  - `data/parsed/<language>/<category>/<slug>.json`
  - Serialización JSON **determinista**: `json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"` para que `git diff` refleje exactamente los artículos modificados entre versiones de World Archery.
- **Ignorado en Git (`.gitignore`):**
  - `data/raw/*` (caché local de PDFs descargados; conservar `.gitkeep`)
  - `data/index/*` (`warules.db` binario regenerable; conservar `.gitkeep`)
  - `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.env`, `*.db`, `*.sqlite*`
- **Reconstrucción e incrementalidad:**
  - `warules-mcp build-index` reconstruye `data/index/warules.db` de forma atómica (`.tmp` → rename) desde `data/parsed/` en segundos y sin red.
  - Al arrancar `warules-mcp serve`, si `warules.db` no existe o su `manifest_hash` difiere de `data/manifest.json`, debe auto-reconstruirse automáticamente.
  - `warules-mcp sync` (`--latest-only`, `--all-history`, `--force`) descarga y parsea solo los documentos nuevos o modificados según `(doc_id, uploaded_at, sha256)`.

---

## 6. Pitfalls reales verificados en `?dir=47` (NO OMITIR)

El crawler, clasificador y parser **deben** superar todos estos casos reales observados en la extranet de World Archery:

1. **Patrones HTML reales de `extranet.worldarchery.sport/documents/?dir=<id>`:**
   - Carpetas: `<tr type="folder" ref="<dir_id>" ... fldName="<name>">` con enlace `?dir=<dir_id>`.
   - Documentos: `<tr ref="<doc_id>" type="document" ... fileName="<name>">` con enlace directo a `https://documents.worldarchery.sport/...` y marca opcional `[Uploaded: YYYY-MM-DD HH:MM]`.
2. **Existe `Book 5.1` (*Para Archery Classification Rules and Regulations*):**
   - El campo `book` debe ser **`str | None`** (`"1"`, `"2"`, `"3"`, `"4"`, `"5"`, `"5.1"`, `"6"`, `"7"`), **NUNCA `int`**.
3. **Separación estricta de vigencias (`status`) y diferencias:**
   - Solo la fecha más reciente de `Rule_Book_versions` recibe `status = "active"`; versiones anteriores reciben `status = "historical"`.
   - Los archivos `*Difference*` (`EN-Book_5_-_Difference_2026-08-15_Version.pdf`, `EN-Book_1_-_Differences_-_2026-08-15_Version.pdf`, etc.) tienen `category = "rulebook_diff"` y `status = "reference"`. **Nunca** deben aparecer en `search_rules` por defecto.
   - `Inactive_Interpretations_2022-08-15.pdf` tiene `status = "inactive"`.
4. **Inconsistencias de nombres en la última versión (`2026-08-15`):**
   - Algunos archivos mezclan guion bajo en la fecha: `EN-Book_3_-_2026-08_15_Version.pdf`, `EN-Book_2_-_Differences_-_2026-08_15_Version.pdf`. Usar regex tolerantes a `-` y `_` y a singular/plural `Difference(s)`.
5. **Subcarpetas anidadas en `Bylaws`:**
   - `Bylaws/English/2021-2023` y `2023-2025` tienen subcarpetas internas → el crawler debe ser **recursivo sin profundidad fija** con control `visited_dirs: set[str]`.
6. **Nombres irregulares y duplicados en `Interpretations`:**
   - Hay nombres como `Kinesio_tape.pdf.pdf` (doble extensión) o `2025 - 21 Octobre` (mes en francés dentro de carpeta inglesa).
   - `Inactive_Interpretations_2022-08-15.pdf` aparece tanto en `?dir=48` como en `?dir=61` → **deduplicar por `doc_id` / `source_url`**.
7. **Archivo `.doc` en la raíz `?dir=47`:**
   - `Constitution_and_Rules_Form1.doc` no es PDF → registrar en `manifest.json` con `category="form"`, `status="reference"`, `parse_status="unsupported_format"` sin abortar la sincronización.
8. **PDFs escaneados sin capa de texto (p. ej. documentos históricos antiguos):**
   - Si una lectura con PyMuPDF extrae `< 20` caracteres útiles en todo el documento, marcar `parse_status="scanned_no_text"` y `sections=[]` sin lanzar excepción.

---

## 7. Contratos técnicos exactos (Modelos, SQLite y MCP)

### 7.1 Categorías, estados y campos clave (`models.py`)
- `DocumentCategory`: `"rulebook" | "rulebook_diff" | "interpretation" | "bylaw" | "policy" | "appeal" | "form"`
- `DocumentStatus`: `"active" | "historical" | "inactive" | "reference"`
- `ParseStatus`: `"parsed" | "scanned_no_text" | "unsupported_format" | "error"`
- `ParsedSection`: `section_id`, `doc_id`, `language`, `category`, `status`, `book` (`str | None`), `chapter`, `article_ref` (normalizado sin punto final, ej. `"11.4.2.1"`), `title`, `body` (Markdown incluyendo tablas extraídas de PyMuPDF), `page_start`, `page_end`, `referenced_articles`, `order_index`.
- `ParsedDocument`: `schema_version="1.0"`, `doc_id`, `title`, `language`, `category`, `status`, `book`, `version_date`, `period`, `uploaded_at`, `source_dir_id`, `source_path`, `source_url`, `file_ext`, `sha256`, `parse_status`, `parse_error`, `page_count`, `sections`.
- `Manifest`: `schema_version="1.0"`, `source_root_url`, `corpus_version` (fecha de la última versión en World Archery), `default_language="en"`, `available_languages`, `detected_languages_upstream`, `latest_rulebook_version`, `last_synced_at`, `documents`.

### 7.2 Esquema SQLite (`data/index/warules.db`)
- `metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL)` — incluir `corpus_version`, `manifest_hash`, `default_language`, `available_languages`, `search_mode`.
- `documents(...)` — metadatos por documento con índice en `(language, category, status, book, version_date)`.
- `sections(...)` — secciones indexadas con `rowid` entero para enlazar FTS5 y `vec0`.
- `cross_references(source_section_id, target_article_ref, target_book, relation_type)` — para enlazar automáticamente interpretaciones y bylaws vigentes con artículos del Rulebook.
- `sections_fts` — `VIRTUAL TABLE ... USING fts5(section_id UNINDEXED, article_ref, title, body, book UNINDEXED, language UNINDEXED, category UNINDEXED, status UNINDEXED, tokenize='porter unicode61')`.
- `section_embeddings` (solo si `[semantic]` + `WARULES_SEMANTIC=1`) — `vec0(section_rowid INTEGER PRIMARY KEY, embedding float[dim])`.

### 7.3 Servidor MCP (`src/warules_mcp/server.py` con `FastMCP`)
- **Transportes soportados:** `stdio` (por defecto) y `streamable-http` (configurable por CLI / variables de entorno).
- **Herramientas MCP obligatorias:**
  1. `get_corpus_info()` → devuelve `corpus_version` (fecha oficial de World Archery), `default_language` (`"en"`), `available_languages` (`["en"]`), `detected_languages_upstream`, `last_synced_at`, `search_mode`, conteo por categoría y aviso de idioma vinculante.
  2. `search_rules(query, book=None, category=None, status="active", language="en", include_interpretations=True, limit=8)` → búsqueda híbrida (excluye `rulebook_diff` y `historical` si `status="active"`).
  3. `get_article(article_ref, book=None, version_date=None, language="en")` → devuelve texto completo del artículo + jerarquía + `linked_interpretations` y `linked_bylaws` vigentes + `source_url` y páginas.
  4. `search_interpretations(query, article_ref=None, include_inactive=False, language="en", limit=8)` → búsqueda específica en interpretaciones oficiales (y opcionalmente inactivas).
  5. `get_recent_changes(book=None, version_date=None, query=None, language="en", limit=10)` → consulta los PDFs `rulebook_diff` de la última versión (o versión indicada).
  6. `list_documents(category=None, status="active", book=None, language="en")` → lista documentos indexados con versión, fecha de subida y enlace oficial.
- **Errores estructurados:** no silenciar idiomas no disponibles (`LANGUAGE_NOT_AVAILABLE`) ni artículos inexistentes (`ARTICLE_NOT_FOUND`); devolver mensajes claros con sugerencias válidas (`available_languages`, libros válidos, etc.).

---

## 8. Documentación obligatoria en español (`/docs`)

La base de documentación en español ya existe en `docs/` y debe mantenerse sincronizada cuando cambie el comportamiento público o se actualice `corpus_version`:
1. [docs/README.md](docs/README.md) — Índice de documentación técnica, de usuario y especificaciones.
2. [docs/arquitectura-tecnica.md](docs/arquitectura-tecnica.md) — Diseño de componentes, diagramas Mermaid (`flowchart TD` / `flowchart LR`), ADRs, persistencia Git, SQLite + búsqueda híbrida 3 capas, soporte multi-idioma y despliegue local/remoto.
3. [docs/guia-de-usuario.md](docs/guia-de-usuario.md) — Guía para deportistas, jueces y mantenedores: qué contiene el MCP, aviso del idioma inglés en v1, cómo preguntar en español, ejemplos reales (arco desnudo, flecha rebotada, apelaciones, interpretaciones recientes, cambios 2026), cómo interpretar citas/vigencias/`corpus_version` y cómo actualizar con `warules-mcp sync`.
4. [docs/desarrollo-sdd-tdd.md](docs/desarrollo-sdd-tdd.md) — Guía de flujo SDD + TDD con prompts y buenas prácticas para trabajar en el repo con Cline y Qwen.

---

## 9. Plan de ejecución paso a paso para Cline (`T01`–`T17`)

La estructura base del repositorio, `specs/`, `docs/`, `.clinerules/`, `README.md`, `.gitignore`, `pyproject.toml` y Git (`origin` → `https://github.com/laralbir/warules-mcp.git`) **ya están preparados**. Empieza directamente en **`T01`** siguiendo [specs/tasks.md](specs/tasks.md), ejecutando una tarea por iteración con ciclo SDD → RED → GREEN → REFACTOR → Verificación:

*(Nota de entorno local: crear el entorno con `python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"`; `uv` es opcional si está disponible).*

- **`T01` — Bootstrap de paquete (`src/warules_mcp/__init__.py`, `tests/conftest.py`), modelos Pydantic y normalización de referencias (`models.py`):** tests de validación, `book="5.1"`, `normalize_article_ref`.
- **`T02` — Persistencia determinista JSON y `manifest.json` (`storage.py`):** tests de ordenación, `sort_keys=True`, idempotencia byte a byte.
- **`T03` — Crawler recursivo HTML de `?dir=47` (`crawler.py`):** tests con `respx` + fixtures HTML reales (subcarpetas anidadas, deduplicación `?dir=48`/`?dir=61`, detección de `French`, extracción `[Uploaded: ...]`).
- **`T04` — Clasificador de documentos y anomalías reales (`classifier.py`):** tests cubriendo `2026-08_15`, `Difference`/`Differences`, `Book 5.1`, `Inactive_Interpretations`, `Kinesio_tape.pdf.pdf`, `2025 - 21 Octobre`, `.doc`, cálculo dinámico de versión más reciente (`corpus_version`).
- **`T05` — Parser PDF con PyMuPDF (`pdf_parser.py`):** tests con PDFs sintéticos generados en fixture (capítulos, artículos, tablas Markdown, limpieza de cabeceras/pies, PDF escaneado sin texto).
- **`T06` — Detector de referencias cruzadas (`cross_refs.py`):** tests para extraer `Art. 11.4.2.1`, `Book 3, 11.1.2`, `Book 5.1, Art. 3.2`, etc.
- **`T07` — Orquestador de sincronización incremental (`sync.py`):** tests con `respx` verificando salto de archivos sin cambios, `--latest-only`, `--all-history`, `--force`, actualización de `manifest.json` y `corpus_version`.
- **`T08` — Constructor de índice SQLite + FTS5 (`index_builder.py`):** tests de creación atómica, esquema completo, `metadata['corpus_version']`, auto-rebuild si falta o cambia `manifest_hash`.
- **`T09` — Motor de búsqueda híbrida Capas 1+2 + glosario ES↔EN (`search.py`):** tests de lookup exacto, BM25, sanitización FTS5, enriquecimiento con interpretaciones/bylaws activos, exclusión de `rulebook_diff`/`historical` por defecto.
- **`T10` — Capa semántica opcional + RRF (`semantic.py`):** tests con mock de proveedor de embeddings verificando RRF (`k=60`) y degradación limpia cuando `WARULES_SEMANTIC` está desactivado o falta `sqlite-vec`.
- **`T11` — Servidor `FastMCP` (`server.py`):** tests de contrato MCP en memoria verificando `instructions` de idioma `en`, todas las herramientas (`get_corpus_info` hasta `list_documents`) y errores estructurados (`LANGUAGE_NOT_AVAILABLE`, `ARTICLE_NOT_FOUND`).
- **`T12` — CLI `warules-mcp` (`cli.py`):** tests de subcomandos `sync`, `build-index`, `serve`, `status`.
- **`T13` — Batería de evaluación normativa ES/EN:** tests de regresión con preguntas reales de jueces y deportistas (arco desnudo, rebote/traspaso de flecha, fallo de equipo, clasificación para-archery Book 5.1, apelaciones, interpretaciones recientes).
- **`T14` — Sincronización real inicial (opcional/manual) y revisión final de `/docs`:** verificar con `warules-mcp sync --latest-only` (fuera de `pytest`), revisar `git status` confirmando que `data/parsed/` y `data/manifest.json` están listos para Git y `data/raw/` + `data/index/` quedan ignorados.
- **`T15`–`T17` (Fase 2 — GitHub Pages):** exportador `warules-mcp export-web` (`web_export.py`), SPA estática en `web/` con `@sqlite.org/sqlite-wasm` y workflow `.github/workflows/pages.yml` según [specs/06-github-pages-web.md](specs/06-github-pages-web.md).

---

## 10. Convenciones Git (Git Flow + Conventional Commits v1.0.0)

- **Git Flow:**
  - `main`: producción estable (tags `vX.Y.Z` y `rules-YYYY-MM-DD`; fuente de GitHub Pages).
  - `develop`: integración continua de tareas SDD/TDD.
  - `feature/<txx>-<slug>`: una rama por tarea desde `develop` (ej. `feature/t01-models`, `feature/t15-github-pages`).
  - `release/<version>` y `hotfix/<slug>`: según flujo estándar Git Flow.
- **Conventional Commits v1.0.0** (`https://www.conventionalcommits.org/en/v1.0.0/`):
  - Formato: `<type>(<scope>): <description>` (`feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`, `build`, `perf`; scopes `models`, `storage`, `crawler`, `classifier`, `parser`, `cross-refs`, `sync`, `index`, `search`, `semantic`, `mcp`, `cli`, `web`, `data`, `specs`, `docs`).
  - Usar `!` o footer `BREAKING CHANGE:` ante cambios incompatibles.
  - Ejemplo al actualizar normativa: `chore(data): sync world archery rules 2026-08-15`.

---

## 11. Checklist rápido antes de entregar cualquier cambio

- [ ] ¿Leí o actualicé la spec correspondiente en `/specs/` antes de programar?
- [ ] ¿Escribí primero el test en `/tests/` y lo vi fallar (RED)?
- [ ] ¿Ningún test hace peticiones de red reales?
- [ ] ¿`pytest` pasa al 100% después de mi última edición?
- [ ] ¿`ruff check src tests` termina sin errores?
- [ ] ¿`corpus_version` respeta la fecha oficial de World Archery y el idioma `en` se comunica explícitamente?
- [ ] ¿Trabajé en la rama Git Flow correspondiente y seguí Conventional Commits v1.0.0 en los commits?
- [ ] ¿Actualicé `/docs/` (en español) y `specs/tasks.md` si corresponde?
