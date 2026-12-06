# Regla 01 — Flujo SDD + TDD Obligatorio (Cline)

1. **Lee `AGENTS.md` y `specs/tasks.md` al inicio de cada sesión.**
2. **Trabaja exactamente una tarea (`Txx`) cada vez**, empezando por `T01` (la estructura SDD, `/specs`, `/docs` y `pyproject.toml` ya están preparados).
3. **Spec primero (SDD):** antes de crear o editar cualquier módulo en `src/warules_mcp/`, lee la spec asignada a la tarea en `specs/`. Respeta exactamente los nombres de clases, campos Pydantic, tablas SQLite, firmas de herramientas MCP y rutas definidas en `specs/`.
4. **Tests primero (TDD):**
   - Escribe primero el archivo de tests correspondiente en `tests/` según `specs/05-tdd-test-plan.md`.
   - Ejecuta `pytest <archivo_test>` para verificar el estado **RED**.
   - Implementa en `src/warules_mcp/` hasta lograr **GREEN**.
   - Refactoriza manteniendo todos los tests en verde.
5. **Sin red en tests:** usa `respx` y fixtures en `tests/fixtures/` para simular respuestas HTML/PDF de World Archery.
6. **Git Flow y Conventional Commits v1.0.0:** trabaja cada tarea en una rama `feature/<txx>-<slug>` nacida de `develop` (sin commitear directo a `main`) y formatea cada commit según `https://www.conventionalcommits.org/en/v1.0.0/` (`<type>(<scope>): <description>`, p. ej. `feat(models): add Pydantic rulebook models` o `chore(data): sync world archery rules 2026-08-15`).
7. **Cierre de tarea:** ejecuta `pytest` completo y `ruff check src tests`. Marca `[x]` la tarea completada en `specs/tasks.md` y actualiza `/docs` si cambiaste comportamiento visible para el usuario.
