"""Gestor de memoria documental local (02-DOCS/inbox -> raw -> wiki)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
import shutil


def _slugify(name: str) -> str:
    stem = Path(name).stem.lower()
    slug = re.sub(r"[^a-z0-9_-]+", "-", stem).strip("-")
    return slug or "documento"


def ingest_inbox_document(repo_root: Path, filename: str, title: str | None = None) -> Path:
    """Copia un archivo de 02-DOCS/inbox/ a 02-DOCS/raw/ (inmutable) y genera página en wiki/."""
    docs_root = repo_root / "02-DOCS"
    inbox_file = docs_root / "inbox" / filename
    if not inbox_file.exists():
        raise FileNotFoundError(f"No existe {inbox_file}")

    raw_dir = docs_root / "raw"
    wiki_dir = docs_root / "wiki"
    raw_dir.mkdir(parents=True, exist_ok=True)
    wiki_dir.mkdir(parents=True, exist_ok=True)

    # 1. Preservar copia original en raw/ sin borrar inbox/ salvo que el usuario lo decida
    raw_target = raw_dir / inbox_file.name
    shutil.copy2(inbox_file, raw_target)

    # 2. Crear página consolidada en wiki/ con frontmatter YAML (Open Knowledge Format)
    slug = _slugify(inbox_file.name)
    wiki_target = wiki_dir / f"{slug}.md"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    page_title = title or inbox_file.stem.replace("-", " ").replace("_", " ").title()
    body = inbox_file.read_text(encoding="utf-8", errors="replace").strip()

    wiki_content = (
        f"---\n"
        f"title: \"{page_title}\"\n"
        f"source_raw: \"02-DOCS/raw/{inbox_file.name}\"\n"
        f"updated: \"{now_iso}\"\n"
        f"---\n\n"
        f"# {page_title}\n\n"
        f"{body}\n"
    )
    wiki_target.write_text(wiki_content, encoding="utf-8")

    # 3. Actualizar index.md y log.md
    index_path = wiki_dir / "index.md"
    link_line = f"- [{page_title}](./{slug}.md)"
    existing_index = index_path.read_text(encoding="utf-8") if index_path.exists() else "# Wiki Local\n"
    if link_line not in existing_index:
        index_path.write_text(existing_index.rstrip() + "\n" + link_line + "\n", encoding="utf-8")

    log_path = wiki_dir / "log.md"
    log_entry = f"- {now_iso}: Ingerido `{inbox_file.name}` -> `02-DOCS/wiki/{slug}.md`\n"
    existing_log = log_path.read_text(encoding="utf-8") if log_path.exists() else "# Registro Wiki\n"
    log_path.write_text(existing_log.rstrip() + "\n" + log_entry, encoding="utf-8")

    return wiki_target
