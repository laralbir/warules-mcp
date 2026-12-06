# `warules-mcp` — Servidor MCP y Buscador Web de Normativa World Archery

Servidor **Model Context Protocol (MCP)**, pipeline incremental de sincronización y buscador web estático para consultar la normativa oficial de **World Archery** (Libros 1–7, Libro 5.1 de Clasificación Para-Archery, Interpretaciones, Bylaws, Políticas, Apelaciones y Diferencias) junto con las **interpretaciones traducidas y la normativa nacional de la RFETA** (Normativas, Reglamentos, Guías y Manual de Jueces), pensado para **deportistas, jueces y entrenadores**.

- **Buscador web directo (sin instalar nada):** [https://laralbir.github.io/warules-mcp/](https://laralbir.github.io/warules-mcp/)
- **Repositorio:** [https://github.com/laralbir/warules-mcp](https://github.com/laralbir/warules-mcp)
- **Fuentes oficiales indexadas:**
  - World Archery Extranet — Rules (`?dir=47`, corpus vinculante en inglés `en`): [extranet.worldarchery.sport/documents/?dir=47](https://extranet.worldarchery.sport/documents/?dir=47)
  - RFETA — Interpretaciones WA traducidas al español (`es`): [federarco.es/normativas-reglamentos/reglas-de-tiro/interpretaciones](https://www.federarco.es/normativas-reglamentos/reglas-de-tiro/interpretaciones)
  - RFETA — Normativas, Reglamentos, Guías y Jueces (`es`, `rfeta_regulation`): [federarco.es/normativas-reglamentos](https://www.federarco.es/normativas-reglamentos)

---

## Estado actual y cobertura del corpus

- **Versión oficial del Rulebook (`corpus_version`):** `2026-08-15`
- **Idiomas indexados:** `["en", "es"]` (`en` oficial vinculante de World Archery + `es` traducciones de interpretaciones y normativa nacional propia de la RFETA; en caso de discrepancia en reglas internacionales prevalece siempre el texto en inglés de World Archery).
- **Documentos indexados (785 total / 783 PDFs parseados + 2 formularios `.doc`):**
  - `8` Rulebooks (Libros 1–7 y Libro 5.1) + `8` documentos de Diferencias (`2026-08-15`)
  - `379` Interpretaciones (`en` World Archery + `167` en `es` RFETA)
  - `16` Normativas y Reglamentos nacionales RFETA (`es` · categoría `rfeta_regulation`: Campeonatos/Eventos, CNJ, Seguridad, Formación Jueces/Técnicos, Arco Adaptado, Guías y Manual Jueces)
  - `366` Bylaws · `3` Policies · `3` Appeals · `2` Formularios `.doc`

---

## Decisiones clave del proyecto

1. **100 % Python (`>=3.11`) con `MCPServer` (`mcp`) + `PyMuPDF` + `SQLite FTS5`:** extracción estructurada de artículos, tablas Markdown, viñetas y referencias cruzadas desde los PDFs oficiales.
2. **Versionado documental por fecha oficial de World Archery:** `corpus_version` coincide siempre con la fecha publicada en `Rule_Book_versions/<YYYY-MM-DD>` (`2026-08-15`).
3. **Búsqueda Híbrida Estructurada en 3 capas:**
   - **Capa 1 — Lookup estructural exacto:** por libro (`Book 3` / `Libro 3`, `5.1`), número de artículo (`11.1.2`), categoría, vigencia e idioma, devolviendo automáticamente **interpretaciones y bylaws vigentes** vinculados.
   - **Capa 2 — BM25 (`SQLite FTS5`):** búsqueda léxica determinista (`< 50 ms`) con glosario ES↔EN de términos de tiro con arco y soporte bilingüe (`en`, `es` o `all`).
   - **Capa 3 — Semántica opcional (`WARULES_SEMANTIC=1`):** embeddings con `sqlite-vec` fusionados mediante *Reciprocal Rank Fusion* (`k=60`).
4. **Buscador web estático en GitHub Pages (`sqlite-wasm`):** la carpeta [web/](web/) compila en un bundle estático con `@sqlite.org/sqlite-wasm` que ejecuta las consultas SQL/FTS5 íntegramente en el navegador sin backend ni coste de servidor.
5. **Persistencia limpia en Git (Git Flow + Conventional Commits v1.0.0):** se versionan [data/manifest.json](data/manifest.json) y los JSON canónicos deterministas en `data/parsed/<lang>/<category>/<slug>.json`; se ignoran `data/raw/`, `data/index/warules.db` y `dist/`.

---

## Guía rápida (CLI y conexión MCP)

### Instalación local

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### Comandos principales (`warules-mcp`)

```bash
# Construir índice SQLite local desde data/parsed/ (sin descarga de red)
warules-mcp build-index

# Consultar estado, versión del corpus e idiomas indexados
warules-mcp status

# Sincronizar últimas reglas WA (EN) + interpretaciones y normativa RFETA (ES)
warules-mcp sync --latest-only --include-es

# Re-parsear PDFs cacheados en data/raw/ y regenerar índice SQLite
warules-mcp reparse

# Exportar buscador web estático para GitHub Pages
warules-mcp export-web --out dist/web

# Iniciar servidor MCP (stdio o streamable-http)
warules-mcp serve --transport stdio
```

### Conectar en tu cliente MCP (`Claude Desktop`, `Cline`, `Cursor`)

#### Opción A — Local por `stdio`

```json
{
  "mcpServers": {
    "world-archery-rules": {
      "command": "/ruta/a/warules-mcp/.venv/bin/warules-mcp",
      "args": ["serve", "--transport", "stdio"]
    }
  }
}
```

#### Opción B — Remoto por `streamable-http`

```json
{
  "mcpServers": {
    "world-archery-rules": {
      "type": "streamable-http",
      "url": "https://tu-servidor-warules.ejemplo/mcp"
    }
  }
}
```

---

## Estructura del repositorio

```text
warules-mcp/
├── src/warules_mcp/          # Crawler WA & RFETA, parser PDF, FTS5, búsqueda híbrida, MCPServer, CLI y export-web
├── web/                      # Buscador web estático (HTML/CSS/JS + sqlite-wasm + glosario ES↔EN)
├── tests/                    # Suite TDD (pytest + respx + eval queries)
├── .github/workflows/        # CI (ci.yml), Pages (pages.yml) y sync semanal (sync.yml)
├── specs/                    # Especificaciones SDD ejecutables (00..06 + tasks.md)
├── docs/                     # Documentación técnica, guía de usuario y flujo SDD/TDD en español
├── data/
│   ├── manifest.json         # Inventario determinista del corpus
│   ├── parsed/               # JSON canónicos por idioma/categoría (versionados en Git)
│   ├── raw/                  # Caché local de PDFs (ignorado en Git)
│   └── index/                # SQLite FTS5 + vectores opcionales (ignorado en Git)
├── AGENTS.md                 # Reglas operativas SDD + TDD
└── pyproject.toml
```

---

## Documentación y especificaciones

- **Para usuarios y jueces:** [docs/guia-de-usuario.md](docs/guia-de-usuario.md)
- **Arquitectura técnica:** [docs/arquitectura-tecnica.md](docs/arquitectura-tecnica.md)
- **Flujo SDD + TDD + Git Flow:** [docs/desarrollo-sdd-tdd.md](docs/desarrollo-sdd-tdd.md) y [AGENTS.md](AGENTS.md)
- **Especificaciones (`specs/`):** [00-overview](specs/00-overview.md) · [01-domain](specs/01-domain-and-data-model.md) · [02-sync](specs/02-sync-and-parsing.md) · [03-search](specs/03-search-and-retrieval.md) · [04-mcp-interface](specs/04-mcp-interface.md) · [05-tdd](specs/05-tdd-test-plan.md) · [06-github-pages-web](specs/06-github-pages-web.md)
