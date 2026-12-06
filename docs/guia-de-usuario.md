# Guía de Usuario (`warules-mcp`)

Esta guía explica qué información ofrece **`warules-mcp`**, cómo conectarlo a un asistente de IA y cómo sacarle el máximo partido para resolver dudas reglamentarias de **tiro con arco (World Archery)** como deportista, juez o entrenador.

---

## 1. ¿Qué normativa incluye?

El servidor indexa toda la rama oficial **`Rules`** de la extranet de World Archery (`https://extranet.worldarchery.sport/documents/?dir=47`):

- **Rulebook (Libros 1 al 7 + Libro 5.1):**
  - *Book 1:* Constitución y Procedimientos
  - *Book 2:* Eventos
  - *Book 3:* Tiro sobre Diana al Aire Libre y Sala (*Target Archery*)
  - *Book 4:* Campo y 3D (*Field and 3D Archery*)
  - *Book 5:* Normas Varias y Rondas Especiales (*Miscellaneous*)
  - *Book 5.1:* Clasificación de Para-Archery
  - *Book 6:* Antidopaje
  - *Book 7:* Salud de los Atletas y Normativa Médica
- **Interpretaciones oficiales (`Interpretations`):** resoluciones del Comité de Reglas sobre dudas concretas (material, arco desnudo, equipamiento para-archery, indumentaria, etc.), diferenciando las **activas** de las **inactivas**.
- **Bylaws:** enmiendas y disposiciones aprobadas entre congresos.
- **Policies y Appeals:** políticas vigentes y procedimientos de apelación para organizadores y miembros del jurado.
- **Diferencias entre versiones (`Differences`):** disponibles específicamente al consultar cambios recientes entre ediciones.
- **Normativa nacional RFETA (`rfeta_regulation`, en español):** normativas propias de Campeonatos y Eventos RFETA, Reglamento del Comité Nacional de Jueces, Jueces Nacionales de Seguridad, formación de jueces/técnicos, Clasificación Nacional de Arco Adaptado, Guías (Instalaciones, Run-Archery) y Manual de Jueces WA en español.

> **Versión oficial:** La versión del corpus (`corpus_version`) corresponde siempre a la **fecha oficial publicada por el repositorio de World Archery**. La sincronización actual incluida en el repositorio corresponde a **`2026-08-15`** (`600` documentos PDF oficiales de World Archery en inglés + `2` formularios `.doc` + `167` interpretaciones oficiales traducidas al español y `16` normativas/reglamentos nacionales de la **RFETA**).

---

## 2. Idiomas de la normativa (`en` + `es`)

- **Inglés (`en`) — Texto oficial vinculante de World Archery:** todos los Libros del Rulebook (1–7 y 5.1), Diferencias, Bylaws, Políticas, Apelaciones e Interpretaciones originales están indexados en inglés, que prevalece siempre en caso de discrepancia.
- **Español (`es`) — Interpretaciones y normativa RFETA:** el corpus incluye además las `167` fichas de interpretaciones oficiales traducidas y los `16` documentos de normativa nacional, reglamentos y guías publicados en español por la Real Federación Española de Tiro con Arco (`federarco.es`). En el buscador web y en las herramientas MCP puedes filtrar por `"en"`, `"es"` o usar `"all"` para consultar ambos idiomas a la vez.
- **¿Puedo preguntar en español sobre artículos en inglés?** **Sí.** Tanto el buscador web como el servidor MCP incluyen un glosario ES↔EN automático y el asistente traduce tus términos técnicos al inglés para localizar el artículo exacto y responderte **en español** citando **Libro, Artículo, fecha de versión (`corpus_version`), estado de vigencia y enlace al PDF oficial**.

---

## 3. Cómo conectarlo en tu cliente MCP o usarlo en la web

El servidor y el buscador web ya están operativos; puedes usar el buscador directamente en el navegador o conectarlo en clientes compatibles con MCP (`Claude Desktop`, `Cline`, `Cursor`, etc.):

### Opción A — Conexión local (`stdio`)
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

### Opción B — Servidor remoto (`streamable-http`)
Si tu federación o club despliega el servidor en la nube (Cloud Run, Fly.io, Render):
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

### Opción C — Buscador web directo en GitHub Pages (sin MCP ni instalación)
Si solo quieres consultar artículos e interpretaciones desde el navegador o móvil sin usar un cliente MCP ni instalar nada, abre directamente:
- **[https://laralbir.github.io/warules-mcp/](https://laralbir.github.io/warules-mcp/)**

El buscador se ejecuta íntegramente en tu navegador mediante SQLite WebAssembly (`sqlite-wasm`) sobre los corpus `EN` (World Archery) y `ES` (RFETA), con texto enriquecido, enlaces clicables entre interpretaciones y artículos y botones directos al PDF oficial. *(Nota: GitHub Pages aloja el buscador web, no el endpoint remoto del protocolo MCP).*

---

## 4. Ejemplos prácticos de consulta

### Para deportistas y entrenadores
- *"En arco desnudo (*barebow*), ¿puedo usar pesas con goma o amortiguadores y cómo debe pasar el arco por el aro de 12,2 cm?"*
- *"Se me ha roto la cuerda a mitad de una tanda en sala, ¿cuánto tiempo tengo para repararla y qué hago con las flechas que faltan?"*
- *"¿Está permitido llevar cinta kinesiológica (*kinesio tape*) o mallas deportivas según las interpretaciones vigentes?"*

### Para jueces y organizadores
- *"Muéstrame el texto literal del artículo `11.4.2.1` del Libro 3 y dime si tiene interpretaciones activas."*
- *"Una flecha rebota en la diana y otra la traspasa: qué dicen exactamente los artículos aplicables en Target y en Field."*
- *"¿Qué cambios introdujo la versión `2026-08-15` en el Libro 3 y en el Libro 5.1?"*
- *"Cuál es el procedimiento de apelación y el plazo para el jurado en una competición oficial."*

---

## 5. Cómo interpretar las respuestas y vigencias

Cuando el asistente consulte `warules-mcp`, verás siempre estos metadatos de control:
- **`status: active`:** normativa actualmente en vigor. Por defecto el MCP **solo** busca aquí y excluye versiones pasadas y archivos de *Differences*.
- **`status: historical`:** ediciones anteriores del Rulebook (útil solo si comparas reglamentos antiguos).
- **`status: inactive`:** interpretaciones retiradas o ya integradas en el texto del reglamento.
- **`corpus_version`:** fecha oficial de la edición vigente en World Archery.

---

## 6. Mantener la normativa actualizada (para operadores)

Cuando World Archery publique nuevas interpretaciones o una nueva edición del Rulebook:

```bash
# 1. Activar entorno virtual
source .venv/bin/activate

# 2. Descargar y parsear novedades (World Archery EN + interpretaciones RFETA ES)
warules-mcp sync --latest-only --include-es

# (Opcional) Si quieres incluir también todas las versiones históricas anteriores de WA:
warules-mcp sync --all-history --include-es

# 3. Ver estado y versión actual del corpus
warules-mcp status
```

Si trabajas con el repositorio en Git, recuerda commitear únicamente `data/manifest.json` y `data/parsed/` (el `.gitignore` ya excluye `data/raw/` y `data/index/warules.db`).
