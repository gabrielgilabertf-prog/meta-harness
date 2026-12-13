"""Sensores deterministas locales con mensajes accionables para el agente."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys


@dataclass
class SensorResult:
    name: str
    passed: bool
    message: str


def _collect_python_files(repo_root: Path) -> list[Path]:
    py_files: list[Path] = []
    for folder in ("runtime", "src", "tests"):
        base = repo_root / folder
        if base.exists():
            py_files.extend(sorted(base.rglob("*.py")))
    return py_files


def check_python_syntax(repo_root: Path) -> SensorResult:
    """Verifica compilación sintáctica de todos los archivos .py en runtime/, src/ y tests/."""
    py_files = _collect_python_files(repo_root)
    if not py_files:
        return SensorResult("python-syntax", True, "OK (sin archivos .py que compilar)")

    proc = subprocess.run(
        [sys.executable, "-m", "py_compile", *[str(p) for p in py_files]],
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        return SensorResult("python-syntax", True, f"OK ({len(py_files)} archivos compilados sin errores)")
    return SensorResult(
        "python-syntax",
        False,
        f"Error de sintaxis en Python. Corrige el archivo indicado antes de continuar:\n{proc.stderr.strip()}",
    )


def check_typescript_strip_types(repo_root: Path) -> SensorResult:
    """Valida que control/cli.ts y los hooks de .claude/ cargan en Node 22+."""
    cli_path = repo_root / "control" / "cli.ts"
    if not cli_path.exists():
        return SensorResult("ts-control", False, "Falta control/cli.ts")

    proc = subprocess.run(
        ["node", "--experimental-strip-types", str(cli_path), "route", "ping"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return SensorResult(
            "ts-control",
            False,
            f"Fallo en control/cli.ts. Revisa tipos o sintaxis TypeScript:\n{proc.stderr.strip()}",
        )

    return SensorResult("ts-control", True, "OK (control/cli.ts ejecutable)")


def run_sensors(repo_root: Path) -> list[SensorResult]:
    """Ejecuta todos los sensores deterministas del repositorio."""
    return [
        check_python_syntax(repo_root),
        check_typescript_strip_types(repo_root),
    ]


def format_sensors_feedback(results: list[SensorResult]) -> str:
    """Genera un resumen compacto y accionable para inyectar en el entorno del agente."""
    lines = []
    for res in results:
        tag = "PASS" if res.passed else "FAIL"
        lines.append(f"[{tag}] {res.name}: {res.message}")
    return "\n".join(lines)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    results = run_sensors(repo_root)
    all_ok = True
    for res in results:
        status = "PASS" if res.passed else "FAIL"
        print(f"[{status}] {res.name}: {res.message}")
        if not res.passed:
            all_ok = False
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
