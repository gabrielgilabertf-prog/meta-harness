"""Checkpoint local de continuidad entre sesiones (máximo 4.096 bytes, sin secretos)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from typing import Any


def _git_output(repo_root: Path, args: list[str], default: str = "unknown") -> str:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return default


def get_current_branch(repo_root: Path) -> str:
    return _git_output(repo_root, ["rev-parse", "--abbrev-ref", "HEAD"], default="detached")


def save_checkpoint(
    repo_root: Path,
    lane: str,
    last_status: str,
    max_bytes: int = 4096,
) -> Path:
    """Guarda estado observable del repositorio sin prompts, respuestas ni secretos."""
    rsc_dir = repo_root / ".rsc"
    rsc_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = rsc_dir / "checkpoint.json"

    status_lines = _git_output(repo_root, ["status", "--short"], default="").splitlines()
    modified_paths = [line.strip() for line in status_lines if line.strip()][:20]

    payload: dict[str, Any] = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "branch": get_current_branch(repo_root),
        "head": _git_output(repo_root, ["rev-parse", "--short", "HEAD"], default="no-git"),
        "lane": lane,
        "last_status": last_status,
        "modified_paths": modified_paths,
    }

    encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    while len(encoded) > max_bytes and payload["modified_paths"]:
        payload["modified_paths"].pop()
        encoded = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")

    if len(encoded) > max_bytes:
        encoded = encoded[:max_bytes]

    ckpt_path.write_bytes(encoded)
    return ckpt_path


def load_checkpoint(repo_root: Path, max_bytes: int = 4096) -> dict[str, Any] | None:
    """Lee el checkpoint local si existe y respeta el límite de bytes."""
    ckpt_path = repo_root / ".rsc" / "checkpoint.json"
    if not ckpt_path.exists():
        return None
    raw = ckpt_path.read_bytes()[:max_bytes]
    try:
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
