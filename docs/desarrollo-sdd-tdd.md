# Guía de Desarrollo SDD + TDD (Cline y Qwen)

Este proyecto utiliza **Spec-Driven Development (SDD)** y **Test-Driven Development (TDD)** para garantizar calidad, trazabilidad y compatibilidad con asistentes de código como **Cline** y **Qwen**.

---

## 1. Principios de trabajo en este repositorio

1. **Las specs mandan (`specs/`):**
   - `AGENTS.md` resume las reglas globales del proyecto.
   - `specs/00-overview.md`..`05-tdd-test-plan.md` definen los contratos exactos.
   - `specs/tasks.md` marca el orden atómico de tareas (`T01`–`T14`).
   - Si descubres un requisito nuevo, **actualiza primero la spec** antes de modificar código en `src/warules_mcp/`.

2. **TDD estricto (Red → Green → Refactor):**
   - **RED:** escribe el test en `tests/` basándote en `specs/05-tdd-test-plan.md` y comprueba que falla (`pytest tests/test_xxx.py`).
   - **GREEN:** implementa lo mínimo en `src/warules_mcp/` para pasar el test.
   - **REFACTOR:** limpia el código sin duplicación ni funciones largas, manteniendo `pytest` en verde.

3. **Sin peticiones reales en tests:**
   - Todos los tests HTTP usan `respx` y fixtures HTML/PDF locales.

4. **Verificación antes de cerrar cada tarea:**
   ```bash
   pytest
   ruff check src tests
   ```

---

## 2. Cómo trabajar con Cline (VS Code / IDE)

Cline lee automáticamente `AGENTS.md` y las reglas modulares en `.clinerules/`:
- `.clinerules/01-sdd-tdd-workflow.md`
- `.clinerules/02-world-archery-domain.md`

### Flujo recomendado en Cline (una tarea por turno)
1. Empieza en modo **Plan** con un prompt corto indicando la tarea exacta de `specs/tasks.md`.
2. Revisa que Cline cite los tests que va a escribir primero y los ficheros de `src/warules_mcp/` que va a crear.
3. Cambia a modo **Act** para que ejecute **RED → GREEN → REFACTOR → `pytest` + `ruff`**.
4. Verifica que marcó `[x]` en `specs/tasks.md` antes de pasar a la siguiente tarea.

### Prompt plantilla para Cline
```text
Lee AGENTS.md, specs/tasks.md y las specs asociadas a la tarea T01.
Trabaja SOLO la tarea T01 siguiendo TDD estricto:
1. Escribe primero los tests en tests/test_models.py y ejecútalos para confirmar RED.
2. Implementa src/warules_mcp/models.py hasta lograr GREEN.
3. Ejecuta `pytest` y `ruff check src tests`.
4. Marca T01 como [x] en specs/tasks.md.
```

---

## 3. Cómo trabajar con Qwen (u otros modelos locales/CLI)

Los modelos de ventana de contexto más ajustada rinden mucho mejor si acotas exactamente los archivos de entrada por tarea:

### Prompt plantilla para Qwen
```text
Sigue estrictamente AGENTS.md.
Contexto único para esta sesión:
- Tarea: T04 de specs/tasks.md
- Specs: specs/01-domain-and-data-model.md y specs/02-sync-and-parsing.md (§2)
- Tests requeridos: tests/test_classifier.py según specs/05-tdd-test-plan.md

Hazlo en 2 pasos:
1) Crea tests/test_classifier.py y ejecuta pytest (debe fallar).
2) Implementa src/warules_mcp/classifier.py, pasa pytest y ruff check src tests, y actualiza specs/tasks.md.
No modifiques otros módulos fuera del alcance de T04.
```

---

## 4. Git Flow y Conventional Commits v1.0.0

El repositorio sigue **Git Flow** junto con **[Conventional Commits v1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)** (ver `ADR-007` en [specs/00-overview.md](../specs/00-overview.md)):

### Ramas (Git Flow)
- `main`: rama estable de producción (releases `vX.Y.Z`, hitos `rules-YYYY-MM-DD` y despliegue de GitHub Pages). No se trabaja directamente sobre `main`.
- `develop`: rama principal de integración continua.
- `feature/<id>-<slug>`: rama por tarea desde `develop` (ej. `feature/t01-models`, `feature/t15-github-pages`).
- `release/<version>`: preparación de versión desde `develop` hacia `main` y vuelta a `develop`.
- `hotfix/<slug>`: parche urgente desde `main` hacia `main` y `develop`.

### Commits (Conventional Commits v1.0.0)
Formato obligatorio: `<type>(<scope>): <description>` (con `!` o `BREAKING CHANGE:` si rompe compatibilidad).

```text
feat(mcp): add get_article tool with active interpretation cross-refs
test(classifier): cover Book 5.1 and 2026-08_15 filename edge cases
fix(search): sanitize hyphens and colons in FTS5 MATCH queries
docs(specs): specify GitHub Pages sqlite-wasm static explorer
chore(data): sync world archery rules 2026-08-15
```

---

## 5. Preparación del entorno Python

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

*(Si tienes `uv` instalado, puedes usar `uv venv && uv pip install -e ".[dev]"`).*
