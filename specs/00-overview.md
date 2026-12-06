# Spec 00 — Visión General, Alcance y ADRs (`warules-mcp`)

## 1. Propósito

`warules-mcp` es un servidor **Model Context Protocol (MCP)** y un pipeline reproducible de ingesta documental diseñado para que **deportistas, jueces y entrenadores de tiro con arco** consulten mediante asistentes de IA la normativa oficial de **World Archery** con citas exactas de libro, artículo, versión oficial y vigencia.

- **Repositorio:** `https://github.com/laralbir/warules-mcp`
- **Metodología:** **SDD (Spec-Driven Development)** y **TDD (Test-Driven Development)** preparadas para ejecución incremental con **Cline** o **Qwen**.

---

## 2. Alcance exacto de la fuente (`?dir=47`)

La fuente primaria es el árbol completo bajo `Rules` en la extranet documental de World Archery:
- **URL raíz:** `https://extranet.worldarchery.sport/documents/?dir=47`
- **Subárboles incluidos en v1:**
  1. **`Rule_Book_versions` (`?dir=761`):** carpetas fechadas (`2022-09-01`, `2024-01-15`, `2026-01-27`, `2026-03-13`, `2026-08-15`, etc.). La más reciente contiene los **Libros 1–7**, **Book 5.1 (Para Archery Classification Rules and Regulations)** y los PDFs de **`Differences`**.
  2. **`Interpretations` (`?dir=48`):** carpeta `English` (`?dir=61`) con bienios desde `2003-2005` hasta `2025-2027`, además de `Inactive_Interpretations_2022-08-15.pdf` (duplicado en `?dir=48` y `?dir=61`). También existe la carpeta `French` (`?dir=60`), registrada para soporte futuro multi-idioma.
  3. **`Bylaws` (`?dir=64`):** carpeta `English` (`?dir=66`) con bienios desde `2003-2005` hasta `2023-2025`, incluyendo **subcarpetas anidadas** en `2021-2023` y `2023-2025`. También existe `French` (`?dir=65`).
  4. **`Policies` (`?dir=1003`):** políticas oficiales vigentes en PDF (p. ej. *Classifier policy*, *Eligibility rules*, etc.).
  5. **`Appeals` (`?dir=77`):** procedimientos y formulario de apelación para organizadores y miembros del jurado.
  6. **Raíz (`?dir=47`):** contiene `Constitution_and_Rules_Form1.doc` (formato `.doc` binario legado), que se registra sin romper el pipeline.

---

## 3. Requisitos funcionales (RF) y no funcionales (RNF)

### Funcionales
- **RF-01 (Sincronización incremental):** `warules-mcp sync` rastrea recursivamente `?dir=47`, detecta cambios por `(doc_id, uploaded_at, sha256)`, descarga y parsea solo documentos nuevos o modificados, y actualiza `data/parsed/` + `data/manifest.json`.
- **RF-02 (Versionado fiel a World Archery):** la versión de la documentación (`corpus_version`) es siempre la fecha publicada por el repositorio de World Archery (`Rule_Book_versions/<YYYY-MM-DD>`), junto a la fecha de cada documento (`version_date` / `uploaded_at`).
- **RF-03 (Control de vigencia):** distinguir explícitamente entre normativa `active`, versiones anteriores `historical`, interpretaciones `inactive`, y documentos de cambios (`rulebook_diff`). Por defecto las consultas devuelven solo `active`.
- **RF-04 (Referencias cruzadas):** al consultar un artículo (p. ej. `Book 3`, `11.1.2` o `Art. 22.1`), el MCP debe adjuntar automáticamente las interpretaciones y bylaws activos que citan ese artículo.
- **RF-05 (Búsqueda bilingüe ES↔EN en v1):** los usuarios preguntan en español o inglés y el servidor encuentra los artículos oficiales en inglés, informando al agente cliente que el corpus vigente está en inglés (`en`).
- **RF-06 (Extensibilidad multi-idioma):** el modelo de datos, el almacenamiento y todas las herramientas MCP incluyen `language` desde v1 para incorporar español (`es`), francés (`fr`), etc. en versiones futuras.
- **RF-07 (Persistencia en Git):** los documentos parseados se guardan como JSON canónicos deterministas en `data/parsed/` junto a `data/manifest.json` para que Git versione cada cambio normativo con diffs legibles.

### No funcionales
- **RNF-01 (Cero dependencias externas obligatorias en ejecución):** las Capas 1 (lookup exacto) y 2 (BM25 SQLite FTS5) funcionan 100% offline y sin claves API.
- **RNF-02 (Latencia):** < 50 ms p95 para consultas BM25/lookup en el corpus completo.
- **RNF-03 (Determinismo):** mismas entradas producen exactamente el mismo JSON byte a byte.
- **RNF-04 (Observabilidad y trazabilidad):** toda respuesta MCP incluye `corpus_version`, `doc_id`, `source_url`, `book`, `article_ref`, `version_date`, `status` y `page_start`–`page_end`.

---

## 4. Architecture Decision Records (ADRs)

### ADR-001: 100% Python (`>=3.11`) frente a Rust
- **Decisión:** Implementar tanto el pipeline de sincronización/parseo como el servidor MCP (`FastMCP`) en **Python 3.11+**.
- **Motivos:**
  1. El cuello de botella técnico real de `?dir=47` es extraer con fiabilidad texto, jerarquía de artículos y tablas complejas de PDFs heterogéneos (desde 2003 hasta 2026) con `PyMuPDF` (`fitz`). En Rust no existe una librería pura equivalente sin enlazar bindings C/C++ complejos.
  2. El corpus completo ocupa unas decenas de megabytes en SQLite; Python + SQLite FTS5 en C responde en milisegundos.
  3. `FastMCP` ofrece soporte nativo maduro para `stdio` y `streamable-http`.
- **Evolución futura:** Dado que el índice `data/index/warules.db` está desacoplado de `data/parsed/`, en el futuro podría añadirse un binario lector en **Rust** (`rmcp` + `rusqlite`) para despliegues *edge* manteniendo exactamente el mismo pipeline de ingesta en Python.

### ADR-002: Búsqueda Híbrida Estructurada en 3 capas frente a RAG clásico o solo BM25
- **Decisión:** Implementar **Búsqueda Híbrida Estructurada en 3 capas**:
  - **Capa 1:** Lookup estructural exacto (`book`, `article_ref`, `category`, `status`, `language`) + grafo de referencias cruzadas.
  - **Capa 2:** **BM25** (`SQLite FTS5` con `bm25()`, tokenizador `porter unicode61` y glosario de sinónimos ES↔EN de tiro con arco).
  - **Capa 3 (Opcional):** Búsqueda vectorial semántica con `sqlite-vec` y fusión por **Reciprocal Rank Fusion (`RRF`, `k=60`)**, activable con `WARULES_SEMANTIC=1`.
- **Por qué es mejor que RAG puro:** En reglamentos deportivos, el *chunking* arbitrario de RAG rompe artículos y tablas y falla en referencias exactas (`11.4.2.1`, `Book 5.1`, *bouncer*, *pass-through*). Además, en MCP el LLM cliente ya actúa como traductor/reformulador de la intención del usuario hacia términos técnicos. BM25 + estructura cubre >90% de casos con latencia <20 ms y cero coste de API; la capa vectorial opcional refuerza consultas puramente conceptuales o clientes con modelos pequeños.

### ADR-003: Persistencia en Git mediante JSON canónicos + SQLite regenerable
- **Decisión:**
  - **Versionar en Git:** `data/manifest.json` + `data/parsed/<lang>/<category>/<slug>.json`.
  - **Ignorar en Git:** `data/raw/` (PDFs originales) y `data/index/warules.db` (SQLite FTS5 + vectores).
- **Motivos:** Evitar archivos binarios grandes en el historial de Git, obtener *diffs* legibles artículo por artículo cuando World Archery publica una nueva versión, y permitir reconstruir `warules.db` en segundos mediante `warules-mcp build-index` (o automáticamente al arrancar el servidor si no existe o si `manifest.json` cambió).

### ADR-004: Estrategia de idioma (v1 `en` explícito → futuro multi-idioma)
- **Decisión:** v1 indexa el corpus inglés (`en`), que es el texto legal vinculante según World Archery, pero modela `language` en documentos, secciones, SQLite y herramientas MCP.
- **Mecanismo de comunicación al agente:** El servidor declara explícitamente en `FastMCP(..., instructions=...)`, en `get_corpus_info()` y en los metadatos de cada respuesta que el corpus actual está en `en`, indicando al agente que traduzca los términos de búsqueda al inglés si el usuario pregunta en otro idioma y que responda al usuario en su idioma aclarando que la fuente oficial vinculante está en inglés.

### ADR-005: Versionado de la documentación por fecha del repositorio World Archery
- **Decisión:** El identificador de versión de la documentación (`corpus_version`) no sigue SemVer arbitrario; adopta directamente la fecha ISO (`YYYY-MM-DD`) de la versión vigente publicada en `Rule_Book_versions` de World Archery (p. ej. `2026-08-15`), y cada documento conserva su propia `version_date` y `uploaded_at`.
- **Motivos:** Para jueces y deportistas, saber si están consultando la edición `2026-08-15` o una anterior es el dato crítico de validez reglamentaria. El código del paquete mantiene su versión de software (`0.1.0`), mientras la documentación y el índice reportan `corpus_version`.

### ADR-006: Web estática complementaria en GitHub Pages (`sqlite-wasm`)
- **Decisión:** GitHub Pages no ejecuta backend (`POST` JSON-RPC del protocolo MCP), por lo que **no** sustituye a un servidor MCP `streamable-http`; sin embargo, en la Fase 2 ([06-github-pages-web.md](06-github-pages-web.md)) se expone un **buscador web 100% estático** en `https://laralbir.github.io/warules-mcp` que ejecuta `@sqlite.org/sqlite-wasm` directamente en el navegador sobre un `warules.db` optimizado exportado desde `data/parsed/`.
- **Motivos:** Permite a cualquier deportista o juez consultar la normativa desde el móvil gratis y sin servidor dedicado, reutilizando el mismo esquema FTS5 y referencias cruzadas.

### ADR-007: Flujo de ramas Git Flow y Conventional Commits v1.0.0
- **Decisión:** Todo el desarrollo del repositorio sigue **Git Flow** junto con la especificación **[Conventional Commits v1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)**.
- **Ramas (Git Flow):**
  - `main`: rama estable de producción y publicación de releases y GitHub Pages (`actions/deploy-pages`). Protegida: solo recibe merges desde `release/*` y `hotfix/*`. Usa tags `vX.Y.Z` para software y `rules-YYYY-MM-DD` para hitos oficiales de normativa World Archery.
  - `develop`: rama principal de integración donde convergen todas las tareas SDD/TDD completadas.
  - `feature/<id>-<slug>`: ramas de trabajo por tarea o funcionalidad (p. ej. `feature/t01-models`, `feature/t15-github-pages`); nacen de `develop` y se integran en `develop`.
  - `release/<version>`: ramas de preparación de versión (p. ej. `release/0.1.0`); nacen de `develop` para estabilización/documentación y se fusionan en `main` (con tag) y de vuelta en `develop`.
  - `hotfix/<slug>`: correcciones urgentes sobre `main`; se fusionan en `main` (con tag) y en `develop`.
- **Mensajes de commit ([Conventional Commits v1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)):**
  - Formato obligatorio: `<type>[optional (<scope>)][!]: <description>` (con cuerpo opcional y footers como `BREAKING CHANGE:`).
  - Tipos permitidos: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`, `build`, `perf`.
  - Scopes recomendados: `models`, `storage`, `crawler`, `classifier`, `parser`, `cross-refs`, `sync`, `index`, `search`, `semantic`, `mcp`, `cli`, `web`, `data`, `specs`, `docs`.
  - Ejemplo de sincronización de corpus: `chore(data): sync world archery rules 2026-08-15`.
