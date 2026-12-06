# Regla 02 — Reglas de Dominio World Archery (`?dir=47`)

Al implementar crawler, clasificador, parser PDF, índice o servidor MCP, ten presentes estas reglas críticas verificadas en la extranet real:

1. **Versionado documental (`corpus_version`):** la versión del corpus es **siempre la fecha oficial del repositorio de World Archery** (`Rule_Book_versions/<YYYY-MM-DD>`, actualmente `2026-08-15`), junto con `version_date` y `uploaded_at` por documento. Se persiste en `data/manifest.json` y `metadata['corpus_version']` de SQLite, y se expone en `get_corpus_info()` y metadatos MCP.
2. **Libro 5.1:** el campo `book` es siempre `str` (`"1"`, `"2"`, `"3"`, `"4"`, `"5"`, `"5.1"`, `"6"`, `"7"`), jamás `int`.
3. **Separación de vigencias:**
   - Solo la carpeta de fecha más reciente en `Rule_Book_versions` es `status="active"`; el resto de versiones fechadas son `status="historical"`.
   - Los archivos `Differences` / `Difference` tienen `category="rulebook_diff"` y `status="reference"`; **nunca** deben aparecer en `search_rules` por defecto.
   - `Inactive_Interpretations_*.pdf` marca interpretaciones `status="inactive"`.
4. **Anomalías reales de nombres y árbol:**
   - `Rule_Book_versions/2026-08-15/EN` contiene archivos con `2026-08_15` y `Difference` en singular.
   - `Bylaws/English/2021-2023` y `2023-2025` tienen subcarpetas anidadas (crawler recursivo obligatorio).
   - `Interpretations` tiene nombres irregulares (`Kinesio_tape.pdf.pdf`, `2025 - 21 Octobre`) y un PDF duplicado en `?dir=48` y `?dir=61` (deduplicar por `doc_id`/`source_url`).
   - `Constitution_and_Rules_Form1.doc` en `?dir=47` es formato `.doc` legado: registrar como `unsupported_format` sin fallar.
5. **Idioma v1 (`en`) y futuro multi-idioma:**
   - El corpus v1 está en inglés (`language="en"`).
   - El servidor MCP debe declararlo en `instructions` y `get_corpus_info()`, y todas las herramientas aceptan `language: str = "en"` para añadir `es`/`fr` en el futuro sin romper compatibilidad.
6. **Persistencia Git determinista:**
   - `data/manifest.json` y `data/parsed/<lang>/<category>/<slug>.json` van a Git con `sort_keys=True`, `indent=2`, `ensure_ascii=False` y `\n` final.
   - `data/raw/` y `data/index/warules.db` se excluyen con `.gitignore`.
