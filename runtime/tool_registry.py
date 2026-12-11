"""Registro y verificación determinista de herramientas en 01-TOOLS/."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys


REQUIRED_FILES = (".env.example", "CREDENTIALS.md", "README.md")


@dataclass
class ToolStatus:
    name: str
    contract_ok: bool
    connection_ok: bool
    message: str

    @property
    def verified(self) -> bool:
        return self.contract_ok and self.connection_ok


def verify_tool_dir(tool_dir: Path) -> ToolStatus:
    """Verifica el contrato de 4 archivos y ejecuta test_connection."""
    missing = [fname for fname in REQUIRED_FILES if not (tool_dir / fname).exists()]
    test_py = tool_dir / "test_connection.py"
    test_sh = tool_dir / "test_connection.sh"

    if not test_py.exists() and not test_sh.exists():
        missing.append("test_connection.py|sh")

    if missing:
        return ToolStatus(
            name=tool_dir.name,
            contract_ok=False,
            connection_ok=False,
            message=f"Contrato incompleto en 01-TOOLS/{tool_dir.name}: faltan {', '.join(missing)}",
        )

    cmd = [sys.executable, str(test_py)] if test_py.exists() else ["bash", str(test_sh)]
    proc = subprocess.run(cmd, cwd=str(tool_dir), capture_output=True, text=True, timeout=15)
    output = (proc.stdout or proc.stderr or "").strip()

    if proc.returncode == 0:
        return ToolStatus(
            name=tool_dir.name,
            contract_ok=True,
            connection_ok=True,
            message=output or "OK",
        )
    return ToolStatus(
        name=tool_dir.name,
        contract_ok=True,
        connection_ok=False,
        message=output or f"test_connection falló con código {proc.returncode}",
    )


def discover_and_verify_tools(repo_root: Path) -> list[ToolStatus]:
    """Descubre todas las herramientas en 01-TOOLS/ y valida su conectividad."""
    tools_root = repo_root / "01-TOOLS"
    if not tools_root.exists():
        return []

    statuses: list[ToolStatus] = []
    for entry in sorted(tools_root.iterdir()):
        if entry.is_dir() and not entry.name.startswith("."):
            statuses.append(verify_tool_dir(entry))
    return statuses
