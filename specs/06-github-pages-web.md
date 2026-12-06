# Spec 06 — Buscador Web Estático en GitHub Pages (`warules-mcp`)

## 1. Alcance y limitación técnica de GitHub Pages

- **URL de publicación:** `https://laralbir.github.io/warules-mcp`
- **Qué NO puede hacer GitHub Pages:** GitHub Pages sirve únicamente archivos estáticos (`GET`) sin backend ni ejecución en servidor; por tanto, **no** puede alojar un endpoint MCP `streamable-http` (`POST` JSON-RPC) ni ejecutar Python en servidor.
  - Los clientes MCP que requieran URL remota deben apuntar a un despliegue `streamable-http` en Cloud Run, Fly.io o Render (o usar `stdio` en local).
- **Qué SÍ hace GitHub Pages (Fase 2):** alojar una **aplicación web estática 100% cliente** que reutiliza directamente los datos parseados (`data/parsed/` + `data/manifest.json`) compilados a una base SQLite optimizada para **WebAssembly en el navegador**. Así deportistas y jueces pueden consultar la normativa desde el móvil o navegador sin instalar nada y con coste cero de servidor.

---

## 2. Arquitectura en el navegador (`@sqlite.org/sqlite-wasm`)

```mermaid
flowchart LR
    PARSED["data/parsed/ + data/manifest.json"] -->|"warules-mcp export-web"| BUNDLE["dist/web/ (index.html + assets + data/warules.db + data/corpus-meta.json)"]
    BUNDLE -->|"GitHub Actions (pages.yml)"| PAGES["GitHub Pages (https://laralbir.github.io/warules-mcp)"]
    PAGES -->|"Carga estática en navegador"| WASM["@sqlite.org/sqlite-wasm (FTS5 en memoria/OPFS)"]
```

- **Motor elegido:** `@sqlite.org/sqlite-wasm` (compilación oficial de SQLite con **FTS5 habilitado**).
- **Esquema compartido:** usa exactamente las mismas tablas (`metadata`, `documents`, `sections`, `cross_references`, `sections_fts`) definidas en [01-domain-and-data-model.md](01-domain-and-data-model.md), por lo que las consultas de Capa 1 (Lookup exacto + cross-refs) y Capa 2 (BM25 + glosario ES↔EN) se comportan de forma equivalente al servidor MCP.
- **Compatibilidad estática:** GitHub Pages no permite escrituras ni ficheros auxiliares `-wal`/`-shm`; por ello, la base exportada **debe** generarse con `PRAGMA journal_mode = DELETE;` y `VACUUM;` para compactar en un único archivo inmutable `warules.db`.

---

## 3. Exportador CLI (`src/warules_mcp/web_export.py`)

Comando CLI:
```bash
warules-mcp export-web --out dist/web [--data-dir data] [--web-src web]
```

### Salida obligatoria en `--out` (`dist/web/`)
1. Copia los archivos estáticos de `web/` (`index.html`, `app.js`, `styles.css`, `glossary.json`, etc.).
2. Genera `dist/web/data/warules.db` optimizado para solo lectura en WASM:
   - Ejecuta `build_index` sobre los datos de `data/parsed/`.
   - Aplica `PRAGMA journal_mode = DELETE;`, `PRAGMA page_size = 4096;` y `VACUUM;`.
   - Excluye tablas vectoriales `vec0` (`section_embeddings`) aunque existieran en local para mantener el `.db` ligero para descarga web.
3. Genera `dist/web/data/corpus-meta.json` determinista (`sort_keys=True`, `indent=2`, `ensure_ascii=False`, `\n` final):
   ```json
   {
     "corpus_version": "2026-08-15",
     "default_language": "en",
     "available_languages": ["en"],
     "detected_languages_upstream": ["en", "fr"],
     "last_synced_at": "2026-12-06T11:50:00Z",
     "official_language_notice": "World Archery binding rules in v1 are indexed in English ('en').",
     "counts_by_category": {
       "rulebook": 8,
       "rulebook_diff": 8,
       "interpretation": 42,
       "bylaw": 15,
       "policy": 3,
       "appeal": 3
     },
     "db_filename": "warules.db",
     "db_size_bytes": 1234567
   }
   ```

---

## 4. Interfaz Web (`web/`) — Requisitos funcionales y UX

1. **Idioma y accesibilidad:**
   - Interfaz en **español**, diseño *mobile-first* pensado para consulta rápida en campo de tiro.
   - Banner visible permanente mostrando `corpus_version` (fecha oficial de World Archery) y el aviso claro de que en v1 el texto oficial vinculante está en **inglés (`en`)**.
   - Selector de idioma preparado en UI (en v1 solo `"en"` activo, leyendo `available_languages` desde `corpus-meta.json`).
2. **Controles de búsqueda y filtros:**
   - Barra de búsqueda instantánea con **glosario ES↔EN** y detección automática de referencias (`11.4.2.1`, `Book 5.1`, etc.).
   - Filtros por: `book` (`Todos`, `1`..`7`, `5.1`), `category` (`rulebook`, `interpretation`, `bylaw`, `policy`, `appeal`, `rulebook_diff`) y `status` (`active` por defecto; toggle explícito para `historical` / `inactive` / `reference`).
3. **Vista detalle de artículo:**
   - Texto completo formateado (incluyendo tablas Markdown renderizadas de forma limpia).
   - Sección automática **"Interpretaciones y Bylaws vigentes relacionados"** consultando `cross_references`.
   - Enlace directo al PDF oficial en `documents.worldarchery.sport` y rango de páginas (`page_start`–`page_end`).
4. **Sección "Conectar por MCP":**
   - Modal o panel informativo explicando cómo usar el mismo proyecto como servidor MCP (`stdio` local o `streamable-http` en servidor remoto).

---

## 5. Despliegue automático (`.github/workflows/pages.yml`)

- **Disparadores (`on`):**
  - `push` a `main` cuando cambien `data/parsed/**`, `data/manifest.json`, `web/**`, `src/warules_mcp/**` o `.github/workflows/pages.yml`.
  - `workflow_dispatch` para reconstrucciones manuales.
- **Pasos del job `build`:**
  1. `actions/checkout@v4`
  2. `actions/setup-python@v5` (`3.12`) + `pip install -e .`
  3. `warules-mcp export-web --out dist/web`
  4. `actions/upload-pages-artifact@v3` (`path: dist/web`)
- **Job `deploy`:** `actions/deploy-pages@v4` con permisos `pages: write` e `id-token: write`.

---

## 6. Pruebas TDD obligatorias (`tests/test_export_web.py`)

- `export_web` crea `dist/web/index.html`, `dist/web/data/warules.db` y `dist/web/data/corpus-meta.json`.
- El `warules.db` exportado reporta `PRAGMA journal_mode` igual a `'delete'` y **no** deja archivos `-wal` ni `-shm`.
- `corpus-meta.json` incluye `corpus_version`, `default_language="en"`, `available_languages=["en"]` y `db_size_bytes > 0`.
- Abrir el `warules.db` exportado en solo lectura permite ejecutar consultas `sections_fts MATCH` y consultar `cross_references` sin errores.
- Si existe una tabla vectorial opcional en el índice fuente, `export_web` la omite en el `.db` destinado a navegador.
