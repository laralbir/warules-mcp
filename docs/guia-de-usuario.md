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

> **Versión oficial:** La versión del corpus (`corpus_version`) corresponde siempre a la **fecha oficial publicada por el repositorio de World Archery**. La sincronización actual incluida en el repositorio corresponde a **`2026-08-15`** (`600` documentos PDF parseados y `2` formularios `.doc` registrados).

---

## 2. Idioma de la normativa (v1)

- En la **versión 1**, todos los documentos oficiales indexados están en **inglés (`en`)**, que es el texto oficial vinculante de World Archery en caso de discrepancia.
- **¿Puedo preguntar en español?** **Sí.** El servidor MCP indica automáticamente al agente de IA que el corpus está en inglés, por lo que el asistente traducirá tus términos al inglés técnico (y el motor cuenta además con un glosario ES↔EN integrado), consultará la normativa oficial y te responderá **en español** citando el **Libro, Artículo, fecha de versión (`corpus_version`), estado de vigencia y enlace al PDF oficial**.
- En futuras versiones está previsto ampliar el soporte a más idiomas (`es`, `fr`, etc.).

---

## 3. Cómo conectarlo en tu cliente MCP

Una vez implementado el servidor (tareas `T01`–`T14` de `specs/tasks.md`), puedes conectarlo en clientes compatibles con MCP (`Claude Desktop`, `Cline`, `Cursor`, etc.) añadiendo a su configuración:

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

### Opción C — Buscador web directo en GitHub Pages (Fase 2, sin MCP)
Si solo quieres consultar artículos e interpretaciones desde el navegador o móvil sin usar un cliente MCP ni instalar nada, en la Fase 2 del proyecto ([specs/06-github-pages-web.md](../specs/06-github-pages-web.md)) se publicará un buscador web estático en `https://laralbir.github.io/warules-mcp` ejecutado localmente en tu navegador con SQLite WebAssembly (`sqlite-wasm`). *(Nota: GitHub Pages aloja el buscador web, no el endpoint remoto del protocolo MCP).*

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

# 2. Descargar y parsear solo las novedades (última versión + interpretaciones/bylaws/policies/appeals)
warules-mcp sync --latest-only

# (Opcional) Si quieres incluir también todas las versiones históricas anteriores:
warules-mcp sync --all-history

# 3. Ver estado y versión actual del corpus
warules-mcp status
```

Si trabajas con el repositorio en Git, recuerda commitear únicamente `data/manifest.json` y `data/parsed/` (el `.gitignore` ya excluye `data/raw/` y `data/index/warules.db`).
