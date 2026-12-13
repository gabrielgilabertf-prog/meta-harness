# Meta-Harness (Nivel 3: Steering y Outer Loop)

Implementación híbrida en **Python** (`runtime/`) y **TypeScript** (`control/`) conectada a **Anthropic API** o **Claude Code CLI**, integrando `rsc-harness` y `rsc-brain`.

> **Importante:** para usar el Meta-Harness es necesario conectarlo a un `rsc-brain` (ver [Conectar rsc-brain](#conectar-rsc-brain)).

## Instalación desde cero

Requisitos: Git, Python 3.10+ y Node.js 22.6+. Para ejecutar con un modelo real, además `ANTHROPIC_API_KEY` o la CLI `claude` (con `--mock` no hace falta).

```bash
git clone https://github.com/gabrielgilabertf-prog/meta-harness.git
cd meta-harness
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python3 -m runtime.agent_loop --task "Lista las reglas de AGENTS.md" --mock
```

El control en TypeScript no necesita `npm install` para ejecutarse.

El comando anterior usa `--mock` y solo comprueba la instalación.

### Conectar rsc-brain

Sin este paso el harness no arranca fuera de `--mock`.

```bash
cp 01-TOOLS/rsc-brain/.env.example 01-TOOLS/rsc-brain/.env
```

Edita `01-TOOLS/rsc-brain/.env` (no se versiona):

```bash
RSC_BRAIN_URL=http://localhost:8090      # URL de tu servidor; si es remoto, https://
RSC_BRAIN_API_KEY=<tu token personal>    # generado en rsc-brain
RSC_BRAIN_ID=<slug de tu brain>
```

Comprueba la conexión:

```bash
.venv/bin/python3 01-TOOLS/rsc-brain/test_connection.py
```

## Novedades del Nivel 3

- **Evaluación de riesgo escalada (`control/risk_evaluator.ts` + `cli.ts risk`):** Clasifica cada tarea y conjunto de cambios en **Tier 0** (docs/lectura), **Tier 1** (`fresh-context-reviewer`) o **Tier 2** (3 revisores adversariales: `correctness`, `security`, `tests` + `finding-verifier`).
- **Carril ASDD con especificación persistente (`runtime/asdd_spec.py`):** Al encolar una tarea de alto impacto, genera la especificación de 4 preguntas en `.rsc/specs/<approval_id>.json`.
- **Agente Verificador Escéptico y Review Ledger (`runtime/finding_verifier.py`):** Consolida hallazgos duplicados, refuta afirmaciones sin evidencia determinista y aplica un tope de 3 rondas por tarea en `.rsc/review_ledger.json`.
- **Suite de evaluaciones automatizadas (`runtime/eval_runner.py` + `.agents/evaluations/level3_eval.json`):** Mide precisión de carriles, niveles de riesgo, hooks y verificador.

## Comandos rápidos

```bash
# Ejecutar en modo simulación o con Claude Code CLI
.venv/bin/python3 -m runtime.agent_loop --task "Lista las reglas de AGENTS.md" --backend claude-cli
.venv/bin/python3 -m runtime.agent_loop --task "Lista las reglas de AGENTS.md" --mock

# Evaluar riesgo manualmente (Tier 0 / 1 / 2)
node --experimental-strip-types control/cli.ts risk '{"task":"Actualiza auth JWT","lane":"ASDD","changedPaths":["runtime/auth.py"],"diffLines":45}'

# Ejecutar suite de evaluaciones Nivel 3
PYTHONPATH=. .venv/bin/python3 -m runtime.eval_runner --suite .agents/evaluations/level3_eval.json

# Pruebas completas (Python + TypeScript + Sensores)
PYTHONPATH=. .venv/bin/python3 -m unittest discover -s tests/agent-harness -t tests/agent-harness -v
node --experimental-strip-types --test tests/agent-harness/test_control.ts
.venv/bin/python3 -m runtime.sensors
```
