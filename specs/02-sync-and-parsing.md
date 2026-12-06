# Spec 02 — Crawler, Clasificación, Parseo PDF y Sincronización

## 1. Estructura HTML real de la Extranet (`extranet.worldarchery.sport`)

El crawler (`src/warules_mcp/crawler.py`) recorre `https://extranet.worldarchery.sport/documents/?dir=47` mediante HTTP GET recursivo sin límite fijo de profundidad (para cubrir subcarpetas anidadas como `Bylaws/English/2021-2023` y `2023-2025`).

### Patrones HTML verificados en el servidor real
- **Carpetas:** filas `<tr type="folder" ref="<dir_id>" fldName="<name>">` con enlace `<a class="filename" href="?dir=<dir_id>">`.
- **Documentos:** filas `<tr ref="<doc_id>" type="document" fileName="<display_name>">` con enlace `<a class="filename" href="https://documents.worldarchery.sport/...">` y marca opcional `[Uploaded: YYYY-MM-DD HH:MM]`.
- **Control de ciclos y deduplicación:**
  - Mantener un `visited_dirs: set[str]` para no entrar en bucles si hubiera enlaces circulares.
  - Deduplicar documentos por `source_url` (o `doc_id`): por ejemplo, `Inactive_Interpretations_2022-08-15.pdf` aparece tanto en `?dir=48` como en `?dir=61`. Si ya se descubrió por `source_url`, conservar una única entrada (priorizando la ruta más específica).
- **Filtro de idioma en v1:**
  - Las carpetas `French` o `fr` (`?dir=60`, `?dir=65`, etc.) se detectan y se registran en `manifest.detected_languages_upstream` (p. ej. `["en", "fr"]`), pero en v1 **no se descargan ni parsean** salvo que en el futuro se pase `--languages fr` explícitamente.

---

## 2. Reglas de clasificación (`src/warules_mcp/classifier.py`)

El clasificador asigna `(language, category, status, book, version_date, period)` a partir de `(source_path, filename, source_url)` tolerando las anomalías reales detectadas:

### 2.1 `Rule_Book_versions` y cálculo de `corpus_version`
- Ruta contiene `Rule_Book_versions/<version_dir>/EN`:
  - `language = "en"`
  - `version_date`: extraído de `<version_dir>` (`YYYY-MM-DD`).
  - Detección de libro (`book`) en nombre de archivo con regex tolerante:
    - `Book[ _-]*(\d+(?:\.\d+)?)` → captura `"1"`, `"2"`, ..., `"5"`, `"5.1"`, `"6"`, `"7"`.
  - Detección de diferencias (`category = "rulebook_diff"`, `status = "reference"`):
    - Si el nombre o URL contiene `Difference` o `Differences` (case-insensitive, tolerando singular/plural y guiones/guiones bajos como `2026-08_15`).
  - En caso contrario (`category = "rulebook"`):
    - Calcular `latest_rulebook_version` como la fecha `YYYY-MM-DD` máxima entre todas las carpetas válidas de `Rule_Book_versions`.
    - Asignar `corpus_version = latest_rulebook_version` (la versión de la documentación es la fecha oficial de World Archery).
    - `status = "active"` **únicamente** si `<version_dir> == latest_rulebook_version`; el resto son `status = "historical"`.

### 2.2 `Interpretations`
- Ruta contiene `Interpretations`:
  - Si el nombre/URL contiene `Inactive` → `category = "interpretation"`, `status = "inactive"`.
  - En caso contrario → `category = "interpretation"`, `status = "active"`.
  - `period`: si hay carpeta `YYYY-YYYY` (ej. `2025-2027`), guardarla en `period`.
  - `version_date`: extraer fecha del nombre si existe (tolerando variantes reales como `2025 - 21 Octobre`, `2026 - 04 Aug`, `2023 - 15 December`), normalizada a `YYYY-MM-DD` cuando sea posible, o `None` si no hay fecha explícita (ej. `Sport_Leggings.pdf`, `Kinesio_tape.pdf.pdf`).

### 2.3 `Bylaws`
- Ruta contiene `Bylaws/English`:
  - `category = "bylaw"`, `status = "active"`, `language = "en"`.
  - `period`: primer segmento `YYYY-YYYY` encontrado en `source_path` (independiente de si hay subcarpetas anidadas dentro).

### 2.4 `Policies` y `Appeals`
- Ruta contiene `Policies` → `category = "policy"`, `status = "active"`, `language = "en"`.
- Ruta contiene `Appeals` → `category = "appeal"`, `status = "active"`, `language = "en"`.

### 2.5 Otros archivos / formatos
- Si `file_ext != "pdf"` (ej. `Constitution_and_Rules_Form1.doc`):
  - `category = "form"`, `status = "reference"`, `parse_status = "unsupported_format"`.

---

## 3. Reglas de parseo PDF (`src/warules_mcp/pdf_parser.py`)

Se utiliza **PyMuPDF (`fitz`)**:

1. **Detección de PDF vacío / escaneado:**
   - Si todas las páginas tienen `< 20` caracteres de texto extraíble tras limpiar espacios, devolver `parse_status = "scanned_no_text"` con `sections = []` sin lanzar excepción.
2. **Limpieza de cabeceras y pies de página repetidos:**
   - Detectar líneas idénticas repetidas en la parte superior/inferior en >= 50% de páginas (ej. números de página, pie `World Archery Rulebook - Book X`) y eliminarlas antes de segmentar.
3. **Extracción de tablas:**
   - Usar `page.find_tables()` (cuando esté disponible en PyMuPDF) para convertir tablas (distancias, diámetros de diana, tiempos, clasificaciones) a formato **Markdown table** (`| col1 | col2 |`) dentro del `body` de la sección correspondiente.
4. **Segmentación estructural según categoría:**
   - **`rulebook`:**
     - Detectar encabezados de **Capítulo** (`Chapter \d+.*`) y de **Artículo** (`^\d+(?:\.\d+){1,4}\.?\s+.*` o `^Appendix\s+\d+.*`).
     - Cada artículo (o subsección con texto sustancial) genera un `ParsedSection` con `book`, `chapter`, `article_ref` normalizado, `title`, `body` íntegro y rango `page_start`–`page_end`.
     - Si una sección inicial (índice/portada/prefacio) no tiene `article_ref`, guardarla con `article_ref = None` y `title = "Front Matter"` o título detectado.
   - **`interpretation` / `bylaw` / `policy` / `appeal` / `rulebook_diff`:**
     - Dividir por encabezados detectables o bloques lógicos por página/asunto (en interpretaciones breves de 1–3 páginas suele ser 1 sección principal o 1 por pregunta/resolución, preservando `page_start`–`page_end`).
     - Extraer todas las referencias a artículos citadas en título y cuerpo mediante `cross_refs.py` (`referenced_articles`).

---

## 4. Flujo de sincronización (`src/warules_mcp/sync.py`) y CLI

### Flags principales
- `warules-mcp sync`:
  - `--latest-only` (por defecto en uso rápido): descarga/actualiza el último Rulebook vigente + todas las `Interpretations`, `Bylaws`, `Policies`, `Appeals` y `rulebook_diff` de la última versión.
  - `--all-history`: incluye además todas las versiones históricas de `Rule_Book_versions`.
  - `--force`: fuerza re-descarga y re-parseo ignorando caché `uploaded_at`/`sha256`.
  - `--data-dir PATH`: ruta base de `data/` (útil para tests y entornos custom).
- `warules-mcp build-index`:
  - Lee únicamente `data/manifest.json` y `data/parsed/**/*.json` (sin red) y reconstruye `data/index/warules.db` de forma atómica (construir en `.tmp` y reemplazar).

### Lógica incremental
1. Rastrear `?dir=47` y clasificar cada elemento descubierto (calculando `corpus_version = latest_rulebook_version`).
2. Comparar contra `data/manifest.json` existente por `doc_id` / `source_url`:
   - Si no cambió `(uploaded_at, status, version_date)` y el archivo `data/parsed/...` ya existe (y no se pasó `--force`), **omitir descarga y parseo**.
   - Si es nuevo o cambió: descargar PDF a `data/raw/<doc_id>.<ext>`, calcular `sha256`, comprobar si el `sha256` + `status` ya coincide; si cambió o faltaba JSON, parsear y escribir el JSON canónico en `data/parsed/<lang>/<category>/<slug>.json`.
3. Recalcular `data/manifest.json` ordenado deterministamente y reconstruir `data/index/warules.db`.
