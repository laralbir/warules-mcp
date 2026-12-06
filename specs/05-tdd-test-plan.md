# Spec 05 — Plan de Pruebas TDD (`pytest`)

## 1. Reglas generales de testing

- Framework: `pytest` + `pytest-asyncio` (`asyncio_mode = "auto"`).
- **Cero red real:** toda petición HTTP se intercepta con `respx` usando fixtures HTML/PDF en `tests/fixtures/`.
- **Aislamiento de disco:** todos los tests usan `tmp_path` / `tmp_data_dirs` (nunca escriben en `data/` del repositorio).
- **Linter obligatorio:** `ruff check src tests`.

---

## 2. Matriz de pruebas por módulo

### `tests/test_models.py` (T01)
- Acepta `book="5.1"` y `book="3"` como `str`; valida tipos de `DocumentCategory` y `DocumentStatus`.
- `normalize_article_ref`:
  - `"Art. 11.4.2.1."` → `"11.4.2.1"`
  - `"Article 22.1"` → `"22.1"`
  - `" 7.2.1.3 "` → `"7.2.1.3"`
- `parse_book_and_article`: `"Book 5.1, Art. 3.2"` → `("5.1", "3.2")`.

### `tests/test_storage.py` (T02)
- Escribir dos veces el mismo `ParsedDocument` y `Manifest` produce hash SHA-256 idéntico de archivo JSON (`sort_keys=True`, `indent=2`, `ensure_ascii=False`, `\n` final).
- `manifest.json` mantiene `documents` ordenados por `doc_id` y conserva `corpus_version`.

### `tests/test_crawler.py` (T03)
- Simular con `respx` el HTML real de `?dir=47`, `?dir=48`, `?dir=61`, `?dir=64`, `?dir=66` (con subcarpetas anidadas en `Bylaws/English/2021-2023/`), `?dir=761`, `?dir=77`, `?dir=1003`.
- Verificar:
  - Descubrimiento recursivo >2 niveles.
  - Deduplicación de `Inactive_Interpretations_2022-08-15.pdf` presente en `?dir=48` y `?dir=61`.
  - Detección de carpeta `French` en `detected_languages_upstream` sin descargarla en v1.
  - Extracción correcta de `uploaded_at` desde `[Uploaded: YYYY-MM-DD HH:MM]`.

### `tests/test_classifier.py` (T04)
- Clasificación exacta de:
  - `EN-Book_3_-_2026-08_15_Version.pdf` → `category="rulebook"`, `book="3"`, `version_date="2026-08-15"`, `status="active"`.
  - `EN-Book_5.1_Para_Archery_Classification_Rules_and_Regulations_2026-08-15_Version.pdf` → `book="5.1"`, `category="rulebook"`, `status="active"`.
  - `EN-Book_5_-_Difference_2026-08-15_Version.pdf` y `EN-Book_2_-_Differences_-_2026-08_15_Version.pdf` → `category="rulebook_diff"`, `status="reference"`.
  - `EN-Book_1_-_2024-01-15_Version.pdf` → `status="historical"` cuando existe `2026-08-15`.
  - `Inactive_Interpretations_2022-08-15.pdf` → `category="interpretation"`, `status="inactive"`.
  - `Kinesio_tape.pdf.pdf` y `2025 - 21 Octobre - Image Stabilised Binoculars` → `category="interpretation"`, `status="active"`.
  - `Constitution_and_Rules_Form1.doc` → `category="form"`, `status="reference"`, `parse_status="unsupported_format"`.
- Cálculo de `corpus_version` igual a la fecha máxima válida de `Rule_Book_versions`.

### `tests/test_pdf_parser.py` (T05)
- Generar PDFs sintéticos en tiempo de test con `fitz.open()` (`insert_text` / `draw_rect` para tabla):
  - Extrae capítulos (`Chapter 11`), artículos (`11.1`, `11.1.2`), limpia pies de página repetidos y convierte tabla a Markdown.
  - PDF sin texto (solo rectángulo/imagen) devuelve `parse_status="scanned_no_text"` y `sections=[]`.

### `tests/test_cross_refs.py` (T06)
- Detecta múltiples referencias en interpretaciones/bylaws: `"See Book 3, Art. 11.4.2.1 and Book 5.1, 3.2; also Article 22.1."` → extrae todas normalizadas.

### `tests/test_sync.py` (T07)
- Primera ejecución descarga y parsea; segunda ejecución sin cambios en `uploaded_at` no vuelve a descargar.
- `--force` re-descarga; `--latest-only` omite versiones históricas de `Rule_Book_versions`.
- `manifest.corpus_version` refleja la fecha oficial más reciente de World Archery.

### `tests/test_index_and_search.py` (T08 + T09)
- Construcción atómica de `warules.db`; auto-rebuild si falta `.db` o cambia `manifest_hash`.
- Lookup exacto por `get_article("11.4.2.1", book="3")` devuelve texto completo + interpretación vinculada vigente.
- `search_rules("arco desnudo pesos")` encuentra secciones de `barebow` gracias al glosario ES↔EN.
- `search_rules` con `status="active"` **nunca** devuelve documentos `rulebook_diff`, `historical` ni `inactive`.
- Sanitización FTS5: consultas con `"11.4.2-1"`, `"(test)"`, `"cuerda:"` no lanzan `OperationalError`.

### `tests/test_semantic.py` (T10)
- Sin `WARULES_SEMANTIC=1` funciona en modo `"hybrid_lexical"`.
- Con mock de embeddings verifica cálculo RRF (`k=60`) combinando ranking BM25 y vectorial.

### `tests/test_mcp_server.py` (T11)
- Cliente MCP en memoria sobre `FastMCP`:
  - `server.instructions` menciona explícitamente `"en"` / inglés y versión de World Archery.
  - `get_corpus_info()` retorna `corpus_version`, `default_language="en"`, `available_languages=["en"]`.
  - Llamar `search_rules(..., language="es")` en v1 devuelve `error_code="LANGUAGE_NOT_AVAILABLE"` con `available_languages=["en"]`.
  - Llamar `get_article("999.999")` devuelve `error_code="ARTICLE_NOT_FOUND"`.
  - `get_recent_changes()` devuelve solo `rulebook_diff`.

### `tests/test_cli.py` (T12) y `tests/test_eval_queries.py` (T13)
- Subcomandos `sync`, `build-index`, `status`, `serve --help`.
- Batería de evaluación con al menos 8 consultas reales de jueces y deportistas (español e inglés) sobre un corpus fixture representativo verificando precisión top-3.
