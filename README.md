# Claude Code Repository Harness + rsc-brain

Plantilla de **Repository Harness** lista para producción que convierte tu directorio de trabajo en un entorno gobernado para **Claude Code** conectado a **rsc-brain** vía MCP.

## Estructura
- `CLAUDE.md` y `AGENTS.md`: reglas operativas, carriles (`Answer`, `FTD`, `ASDD`) y frontera de aislamiento.
- `.claude/settings.json`: *lifecycle hooks* nativos (`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`) y permisos seguros.
- `.claude/skills/`: flujos cargados bajo demanda (`ftd-workflow`, `asdd-outer-loop`, `rsc-brain-memory`).
- `control/`: capa determinista en TypeScript (`lane_router`, `hooks`, `risk_evaluator`, `approval_gate`).
- `runtime/sensors.py`: validación sintáctica Python (`runtime/`, `src/`, `tests/`) y TypeScript (`control/`).
- `01-TOOLS/`: conectores verificables (`rsc-brain`, `sqlite-readonly`).
- `02-DOCS/`: wiki local (`wiki/`), bandeja de entrada (`inbox/`) y fuentes (`raw/`).
- `src/` y `tests/app/`: espacio aislado para tu aplicación.

## Instalación rápida
Tras clonar, desvincula la plantilla para no subir tu proyecto a ella:

```bash
git remote remove origin   # después añade el remoto de tu proyecto
git checkout -b feat/inicio

# Conectar rsc-brain vía MCP en Claude Code
claude mcp add --transport http rsc-brain http://localhost:8090/mcp --scope user
claude mcp login rsc-brain

# Verificar arnés
python3 -m runtime.sensors
node --experimental-strip-types --test tests/agent-harness/test_control.ts
python3 -m unittest discover -s tests/agent-harness -v

# Abrir Claude Code en el directorio de trabajo
claude
```
