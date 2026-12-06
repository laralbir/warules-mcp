# Documentación de `warules-mcp`

Bienvenido a la documentación oficial en español de **`warules-mcp`** (`https://github.com/laralbir/warules-mcp`), el servidor **Model Context Protocol (MCP)** para consultar la normativa oficial e interpretaciones de **World Archery**.

---

## Guías en `/docs`

| Documento | Audiencia | Contenido principal |
| :--- | :--- | :--- |
| [arquitectura-tecnica.md](arquitectura-tecnica.md) | Desarrolladores y mantenedores | Arquitectura del pipeline y del servidor MCP, diagramas Mermaid, ADRs (Python, búsqueda híbrida 3 capas, persistencia en Git, versionado por fecha World Archery, multi-idioma) y despliegue |
| [guia-de-usuario.md](guia-de-usuario.md) | Deportistas, jueces, entrenadores y operadores | Cómo conectar el MCP, aviso del idioma oficial en v1 (`en`), ejemplos de consultas en español, cómo leer citas y vigencias, y actualización de normativa (`warules-mcp sync`) |
| [desarrollo-sdd-tdd.md](desarrollo-sdd-tdd.md) | Contribuidores y agentes (Cline / Qwen) | Metodología SDD + TDD, ciclo Red-Green-Refactor y prompts recomendados para trabajar sobre `specs/tasks.md` |

---

## Especificaciones técnicas SDD (`/specs`)

Las especificaciones ejecutables que gobiernan la implementación y los tests viven en [`../specs/`](../specs/00-overview.md):

- [specs/00-overview.md](../specs/00-overview.md) — Alcance (`?dir=47`), requisitos, versionado documental y ADRs
- [specs/01-domain-and-data-model.md](../specs/01-domain-and-data-model.md) — Taxonomía, modelos Pydantic v2, JSON canónico y esquema SQLite
- [specs/02-sync-and-parsing.md](../specs/02-sync-and-parsing.md) — Crawler recursivo, clasificador, parser PDF con PyMuPDF y CLI
- [specs/03-search-and-retrieval.md](../specs/03-search-and-retrieval.md) — Motor híbrido 3 capas, glosario ES↔EN, cross-refs y RRF
- [specs/04-mcp-interface.md](../specs/04-mcp-interface.md) — Contrato `FastMCP`, `instructions`, herramientas y errores estructurados
- [specs/05-tdd-test-plan.md](../specs/05-tdd-test-plan.md) — Plan de pruebas TDD y batería de evaluación ES/EN
- [specs/06-github-pages-web.md](../specs/06-github-pages-web.md) — Fase 2: buscador web estático en GitHub Pages (`sqlite-wasm`)
- [specs/tasks.md](../specs/tasks.md) — Plan incremental de tareas (`T01`–`T17`)
