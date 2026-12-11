"""Gestión de contexto, reglas, skills progresivas, checkpoint y compactación."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _load_rules(repo_root: Path) -> str:
    rules_dir = repo_root / ".agents" / "rules"
    if not rules_dir.exists():
        return ""
    blocks = []
    for rule_file in sorted(rules_dir.glob("*.md")):
        blocks.append(f"### {rule_file.name}\n{rule_file.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(blocks)


def _load_skills_catalog(repo_root: Path) -> str:
    skills_dir = repo_root / ".agents" / "skills"
    if not skills_dir.exists():
        return ""
    entries: list[str] = []
    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        first_lines = skill_md.read_text(encoding="utf-8").splitlines()[:8]
        summary = " ".join(line.strip() for line in first_lines if line.strip() and line.strip() != "---")
        entries.append(f"- **{skill_md.parent.name}**: {summary[:160]}")
    return "\n".join(entries)


def load_system_context(
    repo_root: Path,
    brain_snippets: list[dict[str, Any]] | None = None,
    checkpoint: dict[str, Any] | None = None,
    verified_tools: list[str] | None = None,
    lane: str | None = None,
) -> str:
    """Ensambla el system prompt con carril activo, AGENTS.md, wiki, reglas, skills, checkpoint y rsc-brain."""
    parts: list[str] = []

    if lane:
        parts.append(
            f"## Carril Activo: {lane}\n"
            f"Esta ejecución opera en el carril **{lane}**. Declara `Carril {lane}` al inicio de tu respuesta."
        )

    agents_md = repo_root / "AGENTS.md"
    if agents_md.exists():
        parts.append("## Reglas del Repositorio (AGENTS.md)\n" + agents_md.read_text(encoding="utf-8"))

    rules_text = _load_rules(repo_root)
    if rules_text:
        parts.append("## Reglas Acotadas (.agents/rules/)\n" + rules_text)

    skills_catalog = _load_skills_catalog(repo_root)
    if skills_catalog:
        parts.append("## Skills Disponibles (carga progresiva)\n" + skills_catalog)

    wiki_index = repo_root / "02-DOCS" / "wiki" / "index.md"
    if wiki_index.exists():
        parts.append("## Wiki Local (02-DOCS/wiki/index.md)\n" + wiki_index.read_text(encoding="utf-8"))

    if checkpoint:
        parts.append(
            "## Checkpoint de Sesión Anterior (.rsc/checkpoint.json)\n"
            + json.dumps(checkpoint, ensure_ascii=False, indent=2)
        )

    if verified_tools is not None:
        tools_str = ", ".join(verified_tools) if verified_tools else "ninguna verificada"
        parts.append(f"## Herramientas Verificadas (01-TOOLS/)\n{tools_str}")

    if brain_snippets:
        formatted = "\n".join(
            f"- [{item.get('topic', 'general')}]: {item.get('snippet', item.get('content', ''))}"
            for item in brain_snippets[:5]
        )
        parts.append("## Memoria Compartida (rsc-brain)\n" + formatted)

    return "\n\n---\n\n".join(parts)


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """Estimación rápida (~4 caracteres por token) para disparar compactación."""
    total_chars = sum(len(str(msg.get("content", ""))) for msg in messages)
    return total_chars // 4


def compact_messages(
    messages: list[dict[str, Any]],
    threshold_tokens: int = 40000,
    keep_last: int = 6,
) -> list[dict[str, Any]]:
    """Compacta salidas antiguas de herramientas si se supera el umbral de tokens."""
    if len(messages) <= keep_last + 1 or estimate_tokens(messages) < threshold_tokens:
        return messages

    first_msg = messages[0]
    recent = messages[-keep_last:]
    omitted_count = len(messages) - keep_last - 1
    summary_msg = {
        "role": "user",
        "content": (
            f"[Contexto compactado automáticamente: se resumieron {omitted_count} mensajes "
            "intermedios de herramientas para preservar la ventana de contexto.]"
        ),
    }
    return [first_msg, summary_msg, *recent]
