"""Gestión de especificaciones ASDD (4 preguntas obligatorias) en .rsc/specs/."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path


@dataclass
class AsddSpec:
    approval_id: str
    task: str
    user_capability: str
    expected_result: str
    invariants: list[str]
    proof_command: str
    created_at: str


def build_asdd_spec(task: str, approval_id: str) -> AsddSpec:
    """Genera una especificación ASDD estructurada con las 4 preguntas clave."""
    return AsddSpec(
        approval_id=approval_id,
        task=task,
        user_capability=f"Ejecutar de forma controlada la tarea de alto impacto: {task}",
        expected_result="Cambio aplicado sobre rama no protegida con revisión adversarial y sensores en verde.",
        invariants=[
            "No exponer secretos ni credenciales en código, logs o rsc-brain.",
            "No realizar commits directos sobre ramas protegidas (main/master).",
            "Superar sensores deterministas (python-syntax, ts-control) y finding-verifier.",
        ],
        proof_command="PYTHONPATH=. .venv/bin/python3 -m unittest discover -s tests/agent-harness -t tests/agent-harness -v",
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def save_asdd_spec(repo_root: Path, spec: AsddSpec) -> Path:
    """Persiste la especificación ASDD en .rsc/specs/<approval_id>.json."""
    specs_dir = repo_root / ".rsc" / "specs"
    specs_dir.mkdir(parents=True, exist_ok=True)
    target = specs_dir / f"{spec.approval_id}.json"
    target.write_text(json.dumps(asdict(spec), ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def load_asdd_spec(repo_root: Path, approval_id: str) -> AsddSpec | None:
    """Carga una especificación ASDD existente si está persistida."""
    target = repo_root / ".rsc" / "specs" / f"{approval_id}.json"
    if not target.exists():
        return None
    data = json.loads(target.read_text(encoding="utf-8"))
    return AsddSpec(**data)
