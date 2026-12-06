# Spec 03 — Motor de Búsqueda Híbrida y Recuperación

## 1. Estrategia elegida: Búsqueda Híbrida Estructurada en 3 capas

### Capa 1 — Lookup Estructural Exacto
- Se activa cuando el usuario o herramienta especifica un `article_ref` (ej. `"11.1.2"`, `"22.1"`), un `book` (`"1"`..`"7"`, `"5.1"`), o cuando la consulta contiene una referencia explícita detectable (regex `\b\d+(?:\.\d+){1,3}\b` o `Book\s+(?:5\.1|[1-7])`).
- Consulta SQL directa sobre `sections` filtrando por `language`, `status`, `book` (si se indica) y `article_ref` exacto o por prefijo (`article_ref = ? OR article_ref LIKE ? || '.%'`).
- Enriquecimiento obligatorio: consulta `cross_references` para adjuntar todas las `interpretation` y `bylaw` con `status = 'active'` cuyo `target_article_ref` coincida con el artículo consultado (o su padre/hijos directos).

### Capa 2 — BM25 sobre SQLite FTS5 (Base obligatoria)
- Siempre disponible sin claves API ni modelos externos.
- Consulta contra `sections_fts` usando `bm25(sections_fts, 0.0, 5.0, 3.0, 1.0)` (mayor peso a coincidencia en `article_ref`, luego `title`, luego `body`).
- **Expansión ligera ES↔EN de términos de tiro con arco (`src/warules_mcp/search.py`):**
  - Antes de lanzar la consulta FTS5, si aparecen términos frecuentes en español se añaden sus equivalentes reglamentarios en inglés como cláusulas `OR` de soporte (manteniendo prioridad alta para los términos originales):
    - `arco desnudo` → `barebow`
    - `poleas` / `compuesto` → `compound`
    - `recurvo` → `recurve`
    - `arco largo` → `longbow`
    - `flecha rebotada` / `rebote` → `bouncer` / `"bounced"`
    - `traspasa` / `atraviesa` → `"pass-through"` / `"pass through"`
    - `cuerda` → `bowstring` / `string`
    - `dactilera` / `tab` → `tab` / `"finger protection"`
    - `visor` / `mira` → `sight`
    - `estabilizador` → `stabiliser` / `stabilizer`
    - `fallo de equipo` / `rotura` → `"equipment failure"`
    - `empate` / `flecha de desempate` → `shoot-off` / `"shoot off"`
    - `tarjeta amarilla` / `tarjeta roja` → `"yellow card"` / `"red card"`
    - `juez` → `judge`
    - `apelación` / `reclamación` → `appeal` / `jury`
- **Sanitización FTS5:** cualquier carácter especial (`-`, `.`, `:`, `"`, `*`, `(`, `)`) que pueda romper la sintaxis `MATCH` de FTS5 debe escaparse o envolverse entre comillas de token seguras.

### Capa 3 — Búsqueda Semántica Opcional (`WARULES_SEMANTIC=1`) + RRF
- Activada solo si `WARULES_SEMANTIC=1` y el extra `[semantic]` (`sqlite-vec`) + proveedor de embeddings configurado están disponibles.
- Si no está activada o falta `sqlite-vec`, el motor **degrada silenciosamente** a Capas 1 + 2 e informa `search_mode = "hybrid_lexical"` (frente a `"hybrid_semantic"`).
- Fusión de rankings entre Capa 2 (BM25) y Capa 3 (distancia coseno `vec0`) mediante **Reciprocal Rank Fusion (RRF)**:
  $$\text{score}_{RRF}(d) = \sum_{r \in \{\text{bm25}, \text{vec}\}} \frac{1}{k + \text{rank}_r(d)}, \quad k = 60$$
- Si hay coincidencia exacta de Capa 1 (ej. número de artículo explícito), ese resultado recibe un impulso determinista para quedar en posición 1.

---

## 2. Filtrado por defecto y reglas de seguridad normativa

1. **`language`:** por defecto `"en"`. Si el usuario solicita un idioma no indexado (p. ej. `"es"` en v1), no devolver resultados vacíos silenciosos: devolver error estructurado `LANGUAGE_NOT_AVAILABLE` indicando `available_languages`.
2. **`status`:**
   - `search_rules` filtra por defecto `status = 'active'` y **excluye** `rulebook_diff` y `historical`.
   - `search_interpretations` filtra por defecto `category = 'interpretation'` y `status = 'active'` (opcional `include_inactive=True`).
   - `get_recent_changes` consulta exclusivamente `category = 'rulebook_diff'` de la última `version_date` (o la versión solicitada).
3. **Recortes de texto (`snippet`):** devolver fragmentos relevantes de hasta ~1200 caracteres en listados de búsqueda para no saturar la ventana de contexto del LLM, y texto completo sin recortar en `get_article`.

---

## 3. Detección de referencias cruzadas (`src/warules_mcp/cross_refs.py`)

Al indexar interpretaciones, bylaws y políticas:
- Buscar patrones como:
  - `(?:Book\s+(?P<book>5\.1|[1-7])\s*[,;:\-]?\s*)?(?:Art(?:icle|\.)?|Rule)?\s*(?P<art>\d+\.\d+(?:\.\d+){0,3})`
- Guardar en `cross_references` la relación `(source_section_id, target_article_ref, target_book, relation_type)`.
- Cuando `target_book` no aparece explícito en la frase, guardar `target_book = NULL` y permitir enlazar cuando `article_ref` sea unívoco o coincida con el libro consultado.
