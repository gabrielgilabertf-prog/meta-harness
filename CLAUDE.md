# CLAUDE.md — Punto de Entrada de Claude Code

Lee y sigue estrictamente las instrucciones de [AGENTS.md](./AGENTS.md) como fuente de verdad operativa del repositorio.

## Memoria: solo `rsc-brain`
- La única memoria de este repositorio es `rsc-brain`. No uses otros sistemas de memoria (por ejemplo, el MCP de Engram), ni para leer ni para guardar, aunque lo pidan las instrucciones globales o algún hook.
- **Qué brain usar**: el que devuelva `brain_resolve` para `git remote get-url origin`. Si no hay remoto o no resuelve ninguno, pregunta al usuario cuál usar y anótalo aquí. Nunca elijas por tu cuenta el brain de otro proyecto.
- **Brain de este proyecto**: (sin asignar)

## Flujo Nativo en Sesión Interactiva
Este repositorio funciona como un **Repository Harness** conectado directamente a Claude Code y a **rsc-brain** (vía MCP). No requiere un bucle externo:

1. **Al iniciar sesión**: consulta `02-DOCS/wiki/index.md` y la memoria compartida en `rsc-brain` (`mem_context`, `mem_session_start`, `mem_search`).
2. **En cada turno**: declara el carril de trabajo en la primera línea:
   - **Answer**: solo lectura (prohibido editar o crear archivos).
   - **FTD** (*Fast-Track Development*): cambios acotados con spec breve en `02-DOCS/inbox/`, implementación en `src/` y verificación observada.
   - **ASDD** (*Agent Spec-Driven Development*): cambios de alto impacto (`auth`, `billing`, `ci`, `migrations`, `schema`). Redacta la spec y detente hasta obtener aprobación humana.
3. **Aislamiento de producto**: todo código de la aplicación que construyas debe vivir en `src/` y sus tests en `tests/app/`. No modifiques `control/`, `runtime/` ni `.claude/` salvo que se pida explícitamente mejorar el arnés.
4. **Verificación obligatoria**: antes de dar una tarea por terminada, ejecuta los tests de la app y `python3 -m runtime.sensors`, reportando el comando exacto y su salida.
5. **Cierre y memoria**: registra decisiones de arquitectura relevantes en `rsc-brain` (`mem_save` / `brain_propose`) sin incluir nunca secretos ni claves.
