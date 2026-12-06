# `warules-mcp` — Servidor MCP de Normativa World Archery

Servidor **Model Context Protocol (MCP)** y pipeline de sincronización para consultar la normativa oficial de **World Archery** (Libros 1–7, Libro 5.1 de Clasificación Para-Archery, Interpretaciones, Bylaws, Políticas y Apelaciones) pensado para **deportistas, jueces y entrenadores**.

- **Repositorio:** [https://github.com/laralbir/warules-mcp](https://github.com/laralbir/warules-mcp)
- **Fuente oficial indexada:** [World Archery Extranet — Rules (`?dir=47`)](https://extranet.worldarchery.sport/documents/?dir=47)

---

## Decisiones clave del proyecto

1. **100% Python (`>=3.11`) con `FastMCP` + `PyMuPDF` + `SQLite FTS5`:** el reto crítico está en extraer con fidelidad tablas, artículos y referencias cruzadas de los PDFs oficiales de World Archery.
2. **Versionado documental por fecha oficial de World Archery:** la versión del corpus (`corpus_version`) coincide siempre con la fecha oficial publicada por World Archery en `Rule_Book_versions/<YYYY-MM-DD>` (p. ej. `2026-08-15`), junto con la fecha de subida de cada documento.
3. **Búsqueda Híbrida Estructurada en 3 capas:**
   - **Capa 1 — Lookup estructural exacto:** por libro, número de artículo (`Book 3`, `11.1.2`), categoría, vigencia e idioma, devolviendo automáticamente las **interpretaciones y bylaws vigentes** vinculados.
   - **Capa 2 — BM25 (`SQLite FTS5`):** búsqueda léxica determinista, sin dependencias externas, < 50 ms y con glosario ES↔EN de términos de tiro con arco.
   - **Capa 3 — Semántica opcional (`WARULES_SEMANTIC=1`):** embeddings multilingües con `sqlite-vec` fusionados mediante *Reciprocal Rank Fusion* (RRF, `k=60`).
4. **Persistencia limpia en Git:**
   - Se versionan en Git `data/manifest.json` y los JSON canónicos deterministas en `data/parsed/<lang>/<category>/<slug>.json` (diffs legibles de cada cambio reglamentario).
   - Se ignoran en Git los PDFs descargados (`data/raw/`) y el índice binario (`data/index/warules.db`), que se regenera en segundos desde `data/parsed/` mediante `warules-mcp build-index`.
5. **Idioma oficial (v1 en inglés `en`, preparado para ampliar idiomas):**
   - En la versión 1 el corpus oficial vinculante indexado está en **inglés (`en`)**.
   - El servidor MCP declara explícitamente al agente cliente este idioma (vía `instructions` de `FastMCP`, `get_corpus_info` y metadatos de respuesta) para que busque en inglés técnico y responda en el idioma del usuario citando el artículo exacto y aclarando que la fuente oficial está en inglés.
   - Toda la estructura de datos y herramientas soporta `language` como dimensión de primer nivel para incorporar español (`es`), francés (`fr`), etc. en versiones futuras.

---

## Estructura y estado del repositorio

Actualmente este repositorio contiene la base completa de **SDD (Spec-Driven Development)**, **TDD**, reglas para **Cline / Qwen** y documentación en español, lista para iniciar la implementación desde la tarea `T01` de [specs/tasks.md](specs/tasks.md):

```text
warules-mcp/
├── AGENTS.md                 # Guía maestra operativa SDD + TDD para Cline y Qwen
├── .clinerules/              # Reglas modulares para Cline
├── specs/                    # Especificaciones ejecutables (00..05 + tasks.md)
├── docs/                     # Documentación técnica, usuario y desarrollo en español
├── data/
│   ├── parsed/               # JSON canónicos por documento (versionados en Git)
│   ├── raw/                  # Caché local de PDFs (ignorado en Git)
│   └── index/                # SQLite FTS5 + vectores opcionales (ignorado en Git)
└── pyproject.toml
```

---

## Documentación y especificaciones

- **Para agentes (Cline / Qwen):** [AGENTS.md](AGENTS.md) y [docs/desarrollo-sdd-tdd.md](docs/desarrollo-sdd-tdd.md)
- **Especificaciones SDD (`specs/`):**
  - [specs/00-overview.md](specs/00-overview.md) — Visión, alcance de `?dir=47`, versionado y ADRs
  - [specs/01-domain-and-data-model.md](specs/01-domain-and-data-model.md) — Taxonomía, esquemas Pydantic/JSON y DDL SQLite
  - [specs/02-sync-and-parsing.md](specs/02-sync-and-parsing.md) — Crawler, clasificación, parser PDF y CLI
  - [specs/03-search-and-retrieval.md](specs/03-search-and-retrieval.md) — Búsqueda híbrida en 3 capas y referencias cruzadas
  - [specs/04-mcp-interface.md](specs/04-mcp-interface.md) — Contrato del servidor FastMCP y herramientas
  - [specs/05-tdd-test-plan.md](specs/05-tdd-test-plan.md) — Estrategia de pruebas y batería de evaluación
  - [specs/06-github-pages-web.md](specs/06-github-pages-web.md) — Fase 2: buscador web estático en GitHub Pages (`sqlite-wasm`)
  - [specs/tasks.md](specs/tasks.md) — Backlog incremental (`T01`–`T17`)
- **Documentación en español (`docs/`):**
  - [docs/README.md](docs/README.md) — Índice general
  - [docs/arquitectura-tecnica.md](docs/arquitectura-tecnica.md) — Arquitectura y diagramas
  - [docs/guia-de-usuario.md](docs/guia-de-usuario.md) — Guía para deportistas, jueces y mantenedores

---

## Cómo empezar a implementar con Cline

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

*(Alternativa opcional si tienes `uv` instalado: `uv venv && uv pip install -e ".[dev]"`).*

Abre `/Users/carlos/Projects/warules-mcp` en **Cline** y pídele:

> *"Lee `AGENTS.md`, `specs/00-overview.md`, `specs/01-domain-and-data-model.md` y `specs/tasks.md`, y ejecuta la tarea `T01` siguiendo estrictamente SDD + TDD."*
