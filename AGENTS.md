# AGENTS.md — Mapa Operativo del Repository Harness

Este archivo es la fuente de verdad operativa del repositorio para cualquier agente o asistente de IA (Claude Code, Codex, Cursor, OpenCode).

## 1. Arranque y Contexto (*Start here*)
- Antes de modificar fronteras del sistema o tomar decisiones de arquitectura, consulta `02-DOCS/wiki/index.md` y la memoria compartida en `rsc-brain` (`mem_context` / `mem_search`).
- Lee la regla más cercana en `.agents/rules/` antes de editar archivos de infraestructura o control.
- Preserva siempre los cambios del usuario que no estén relacionados con la tarea actual.
- Nunca expongas secretos, claves API ni contenidos de `.env`.

## 2. Estructura y Frontera de Aislamiento
- `src/` y `tests/app/`: código y pruebas de la aplicación de negocio (empaquetable por separado).
- `control/`: capa determinista en TypeScript (`route`, `hook`, `risk`, `approval_gate`).
- `runtime/sensors.py`: sensores deterministas locales (sintaxis Python + validación TypeScript).
- `.claude/`: *lifecycle hooks* y *skills* nativas cargadas bajo demanda.
- `01-TOOLS/`: conectores externos verificados con `test_connection.py` (ej. `rsc-brain`, `sqlite-readonly`).
- `02-DOCS/`: conocimiento persistente (`inbox/` para borradores/specs, `wiki/` para documentación consolidada, `raw/` para fuentes originales).

## 3. Carriles de Trabajo (*Trade*)
Declara explícitamente el carril al inicio de cada turno:
- **Answer**: Solo lectura. Prohibido escribir archivos o crear artefactos.
- **FTD (*Fast-Track Development*)**: Para cambios habituales y acotados. Requiere intención, alcance y *checklist* verificado con evidencia observada.
- **ASDD (*Agent Spec-Driven Development*)**: Para cambios complejos o transversales (`auth`, `billing`, `ci`, `migrations`, `schema`). Detén la implementación hasta obtener aprobación humana de la especificación.

## 4. Verificación (*Verification*)
- Reproduce los fallos antes de corregirlos.
- Ejecuta primero el test más pequeño pertinente (`pytest tests/app`) y el sensor determinista (`python3 -m runtime.sensors`).
- Informa siempre el comando exacto y el resultado observado; nunca reclames éxito sin evidencia.

## 5. Límites de Aprobación (*Approval boundaries*)
- Prohibido hacer *commit* directo sobre `main` o `master`. Trabaja siempre en una rama de *feature* o *worktree*.
- Solicita confirmación humana antes de ejecutar comandos destructivos o modificar autenticación, facturación, CI, esquemas o migraciones de base de datos.
- Nunca debilites una comprobación de seguridad ni un test para forzar que pase una validación.
