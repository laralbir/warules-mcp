# Backlog de Implementación SDD + TDD (`specs/tasks.md`)

> **Instrucción para Cline / Qwen:** Ejecuta **una tarea cada vez**, en orden, respetando dependencias. Para cada tarea: lee las specs indicadas → escribe primero los tests en `tests/` (RED) → implementa en `src/warules_mcp/` (GREEN) → refactoriza → ejecuta `pytest` y `ruff check src tests` → marca `[x]`.

---

- [x] **`T00` — Bootstrap SDD + TDD, `.clinerules/`, `/specs`, `/docs`, `pyproject.toml`, `.gitignore` y Git**
  - **Estado:** Completado en la preparación inicial del repositorio.
  - **Nota:** No hay código en `src/` ni tests en `tests/` todavía; empieza directamente en `T01`.

- [x] **`T01` — Bootstrap de paquete Python + Modelos Pydantic y normalización de referencias**
  - **Depende de:** `T00`
  - **Specs a leer:** `specs/01-domain-and-data-model.md`, `specs/05-tdd-test-plan.md`
  - **Archivos:** `src/warules_mcp/__init__.py`, `src/warules_mcp/models.py`, `tests/__init__.py`, `tests/conftest.py`, `tests/test_models.py`
  - **Verificación:** `pytest tests/test_models.py` + `ruff check src tests`

- [x] **`T02` — Persistencia determinista JSON y `manifest.json`**
  - **Depende de:** `T01`
  - **Specs a leer:** `specs/01-domain-and-data-model.md` (§3)
  - **Archivos:** `src/warules_mcp/storage.py`, `tests/test_storage.py`
  - **Criterio clave:** `sort_keys=True`, `indent=2`, `ensure_ascii=False`, `\n` final, `manifest_hash` determinista.
  - **Verificación:** `pytest tests/test_storage.py`

- [x] **`T03` — Crawler recursivo HTML de `extranet.worldarchery.sport/documents/?dir=47`**
  - **Depende de:** `T01`
  - **Specs a leer:** `specs/02-sync-and-parsing.md` (§1)
  - **Archivos:** `src/warules_mcp/crawler.py`, `tests/test_crawler.py`, `tests/fixtures/extranet/*.html`
  - **Criterio clave:** recursión sin profundidad fija, deduplicación por `source_url`, detección de `French` sin descargarlo, extracción `[Uploaded: ...]`.
  - **Verificación:** `pytest tests/test_crawler.py`

- [x] **`T04` — Clasificador de documentos y anomalías reales de World Archery**
  - **Depende de:** `T01`, `T03`
  - **Specs a leer:** `specs/01-domain-and-data-model.md`, `specs/02-sync-and-parsing.md` (§2)
  - **Archivos:** `src/warules_mcp/classifier.py`, `tests/test_classifier.py`
  - **Criterio clave:** `Book 5.1` como `str`, `2026-08_15`, `Difference`/`Differences`, `Inactive_Interpretations`, `Kinesio_tape.pdf.pdf`, `2025 - 21 Octobre`, `.doc`, cálculo de `corpus_version`.
  - **Verificación:** `pytest tests/test_classifier.py`

- [x] **`T05` — Parser PDF estructural con PyMuPDF**
  - **Depende de:** `T01`
  - **Specs a leer:** `specs/02-sync-and-parsing.md` (§3)
  - **Archivos:** `src/warules_mcp/pdf_parser.py`, `tests/test_pdf_parser.py`
  - **Criterio clave:** capítulos/artículos, tablas a Markdown, limpieza de pies repetidos, `scanned_no_text` sin excepción.
  - **Verificación:** `pytest tests/test_pdf_parser.py`

- [x] **`T06` — Detector de referencias cruzadas entre documentos**
  - **Depende de:** `T01`
  - **Specs a leer:** `specs/01-domain-and-data-model.md` (§5), `specs/03-search-and-retrieval.md` (§3)
  - **Archivos:** `src/warules_mcp/cross_refs.py`, `tests/test_cross_refs.py`
  - **Verificación:** `pytest tests/test_cross_refs.py`

- [x] **`T07` — Orquestador de sincronización incremental (`sync.py`)**
  - **Depende de:** `T02`, `T03`, `T04`, `T05`, `T06`
  - **Specs a leer:** `specs/02-sync-and-parsing.md` (§4)
  - **Archivos:** `src/warules_mcp/sync.py`, `tests/test_sync.py`
  - **Criterio clave:** omite sin cambios, soporta `--latest-only`, `--all-history`, `--force`, actualiza `manifest.corpus_version`.
  - **Verificación:** `pytest tests/test_sync.py`

- [x] **`T08` — Constructor de índice SQLite + FTS5 (`index_builder.py`)**
  - **Depende de:** `T02`, `T06`
  - **Specs a leer:** `specs/01-domain-and-data-model.md` (§4)
  - **Archivos:** `src/warules_mcp/index_builder.py`, `tests/test_index_builder.py`
  - **Criterio clave:** construcción atómica `.tmp` → rename, `metadata['corpus_version']`, auto-rebuild por `manifest_hash`.
  - **Verificación:** `pytest tests/test_index_builder.py`

- [x] **`T09` — Motor de búsqueda híbrida Capas 1+2 + glosario ES↔EN (`search.py`)**
  - **Depende de:** `T08`
  - **Specs a leer:** `specs/03-search-and-retrieval.md`
  - **Archivos:** `src/warules_mcp/search.py`, `tests/test_search.py`
  - **Criterio clave:** lookup exacto + cross-refs automáticas, BM25 FTS5 sanitizado, glosario ES↔EN, filtrado estricto de `active`.
  - **Verificación:** `pytest tests/test_search.py`

- [x] **`T10` — Capa semántica opcional + RRF (`semantic.py`)**
  - **Depende de:** `T09`
  - **Specs a leer:** `specs/03-search-and-retrieval.md` (§1 Capa 3)
  - **Archivos:** `src/warules_mcp/semantic.py`, `tests/test_semantic.py`
  - **Criterio clave:** degradación elegante a `"hybrid_lexical"`, RRF `k=60` probado con mock de embeddings.
  - **Verificación:** `pytest tests/test_semantic.py`

- [x] **`T11` — Servidor `FastMCP` (`server.py`)**
  - **Depende de:** `T08`, `T09`, `T10`
  - **Specs a leer:** `specs/04-mcp-interface.md`
  - **Archivos:** `src/warules_mcp/server.py`, `tests/test_mcp_server.py`
  - **Criterio clave:** `instructions` declarando idioma `en` y versión World Archery, las 6 herramientas MCP, errores estructurados, `stdio` y `streamable-http`.
  - **Verificación:** `pytest tests/test_mcp_server.py`

- [x] **`T12` — CLI `warules-mcp` (`cli.py`)**
  - **Depende de:** `T07`, `T08`, `T11`
  - **Specs a leer:** `specs/02-sync-and-parsing.md`, `specs/04-mcp-interface.md`
  - **Archivos:** `src/warules_mcp/cli.py`, `tests/test_cli.py`
  - **Verificación:** `pytest tests/test_cli.py`

- [x] **`T13` — Batería de evaluación normativa ES/EN (`test_eval_queries.py`)**
  - **Depende de:** `T11`
  - **Specs a leer:** `specs/05-tdd-test-plan.md`
  - **Archivos:** `tests/test_eval_queries.py`
  - **Verificación:** `pytest` completo + `ruff check src tests`

- [x] **`T14` — Primera sincronización real y revisión de `/docs` (manual)**
  - **Depende de:** `T12`, `T13`
  - **Comandos:** `warules-mcp sync --latest-only && warules-mcp status`
  - **Verificación:** `git status` muestra `data/manifest.json` y `data/parsed/` listos para versionar e ignora `data/raw/` y `data/index/`.

---

## Fase 2 — Buscador Web Estático en GitHub Pages (`https://laralbir.github.io/warules-mcp`)

- [x] **`T15` — Exportador `warules-mcp export-web` y SQLite optimizado para WASM**
  - **Depende de:** `T08`, `T12`
  - **Specs a leer:** `specs/06-github-pages-web.md` (§2, §3, §6)
  - **Archivos:** `src/warules_mcp/web_export.py`, `src/warules_mcp/cli.py`, `tests/test_export_web.py`
  - **Criterio clave:** `PRAGMA journal_mode=DELETE` + `VACUUM` (sin `-wal`/`-shm`), excluye `vec0`, genera `data/corpus-meta.json` determinista con `corpus_version`.
  - **Verificación:** `pytest tests/test_export_web.py` + `ruff check src tests`

- [x] **`T16` — Aplicación web estática cliente (`web/`) con `@sqlite.org/sqlite-wasm`**
  - **Depende de:** `T15`
  - **Specs a leer:** `specs/06-github-pages-web.md` (§4)
  - **Archivos:** `web/index.html`, `web/app.js`, `web/styles.css`, `web/glossary.json`
  - **Criterio clave:** interfaz en español *mobile-first*, banner con `corpus_version` e idioma vinculante `en`, selector preparado para futuros idiomas, filtros por libro/categoría/vigencia, glosario ES↔EN y render de interpretaciones/bylaws vinculados.
  - **Verificación:** `warules-mcp export-web --out dist/web` + prueba manual sirviendo `dist/web/` en HTTP local

- [x] **`T17` — Workflow de despliegue automático en GitHub Pages (`.github/workflows/pages.yml`)**
  - **Depende de:** `T15`, `T16`
  - **Specs a leer:** `specs/06-github-pages-web.md` (§5)
  - **Archivos:** `.github/workflows/pages.yml`, actualización de `docs/guia-de-usuario.md`
  - **Verificación:** validación sintáctica YAML del workflow y enlace de publicación verificado.
