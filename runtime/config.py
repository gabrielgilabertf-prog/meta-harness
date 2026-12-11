"""Carga de configuración declarativa desde meta-harness.yaml (Nivel 3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import yaml


@dataclass
class HarnessConfig:
    name: str = "meta-harness-level3"
    level: int = 3
    model_name: str = ""
    backend: str = "auto"
    max_tokens: int = 4096
    temperature: float = 0.0
    max_steps: int = 25
    budget_usd: float = 1.00
    compaction_threshold_tokens: int = 40000
    checkpoint_max_bytes: int = 4096
    checkpoint_retention_days: int = 30
    brain_enabled: bool = True
    brain_base_url: str = "http://localhost:8090"
    brain_id: str = "mine"
    brain_mode: str = "review_later"
    protected_branches: list[str] = field(default_factory=lambda: ["main", "master"])
    max_review_rounds: int = 3
    enable_finding_verifier: bool = True
    eval_suite: str = ".agents/evaluations/level3_eval.json"


def load_config(repo_root: Path) -> HarnessConfig:
    config_path = repo_root / "meta-harness.yaml"
    if not config_path.exists():
        return HarnessConfig()

    raw: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    model = raw.get("model", {})
    limits = raw.get("limits", {})
    brain = raw.get("brain", {})
    control = raw.get("control", {})
    outer_loop = raw.get("outer_loop", {})

    return HarnessConfig(
        name=str(raw.get("name", "meta-harness-level3")),
        level=int(raw.get("level", 3)),
        model_name=str(model.get("name", "")),
        backend=str(model.get("backend", "auto")),
        max_tokens=int(model.get("max_tokens", 4096)),
        temperature=float(model.get("temperature", 0.0)),
        max_steps=int(limits.get("max_steps", 25)),
        budget_usd=float(limits.get("budget_usd", 1.00)),
        compaction_threshold_tokens=int(limits.get("context_compaction_threshold_tokens", 40000)),
        checkpoint_max_bytes=int(limits.get("checkpoint_max_bytes", 4096)),
        checkpoint_retention_days=int(limits.get("checkpoint_retention_days", 30)),
        brain_enabled=bool(brain.get("enabled", True)),
        brain_base_url=str(brain.get("base_url", "http://localhost:8090")),
        brain_id=str(brain.get("brain_id", "mine")),
        brain_mode=str(brain.get("mode", "review_later")),
        protected_branches=list(control.get("protected_branches", ["main", "master"])),
        max_review_rounds=int(outer_loop.get("max_review_rounds", 3)),
        enable_finding_verifier=bool(outer_loop.get("enable_finding_verifier", True)),
        eval_suite=str(outer_loop.get("eval_suite", ".agents/evaluations/level3_eval.json")),
    )
