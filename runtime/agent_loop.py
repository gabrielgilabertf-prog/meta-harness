"""Bucle principal del agente (Nivel 3: Steering, rsc risk, ASDD Spec, Finding Verifier y rsc-brain /v1)."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from runtime.anthropic_client import AnthropicAdapter, ToolCall
from runtime.asdd_spec import build_asdd_spec, save_asdd_spec
from runtime.brain_client import BrainClient
from runtime.budget import BudgetTracker
from runtime.checkpoint import get_current_branch, load_checkpoint, save_checkpoint
from runtime.config import load_config
from runtime.context_manager import compact_messages, load_system_context
from runtime.docs_manager import ingest_inbox_document
from runtime.finding_verifier import (
    FindingVerifier,
    ReviewLedger,
    collect_deterministic_findings,
)
from runtime.sensors import format_sensors_feedback, run_sensors
from runtime.tool_registry import discover_and_verify_tools


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "read_file",
        "description": "Lee un archivo de texto dentro del repositorio.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Ruta relativa al repositorio"}},
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": "Escribe un archivo dentro del repositorio (bloqueado en carril Answer; dispara sensores).",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "run_command",
        "description": "Ejecuta un comando de terminal verificado por hooks de seguridad.",
        "input_schema": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    {
        "name": "brain_search",
        "description": "Consulta la memoria compartida en rsc-brain antes de decidir.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "brain_save_journal",
        "description": "Guarda una decisión o lección aprendida en el Journal de rsc-brain (redacta secretos).",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string"},
                "content": {"type": "string"},
                "kind": {"type": "string", "enum": ["decision", "learning", "attempt", "fact"]},
                "title": {"type": "string"},
            },
            "required": ["topic", "content"],
        },
    },
    {
        "name": "brain_propose",
        "description": "Envía una propuesta de actualización al Wiki de rsc-brain para revisión en 'Review later'.",
        "input_schema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Dirección o slug de la página wiki (ej. 'architecture/auth')"},
                "title": {"type": "string"},
                "content": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["slug", "title", "content"],
        },
    },
    {
        "name": "ingest_doc",
        "description": "Ingiere un documento de 02-DOCS/inbox/ hacia raw/ y wiki/.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filename": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["filename"],
        },
    },
]


def call_control_cli(repo_root: Path, args: list[str]) -> dict[str, Any]:
    """Invoca la capa de control en TypeScript mediante contrato JSON."""
    proc = subprocess.run(
        ["node", "--experimental-strip-types", str(repo_root / "control" / "cli.ts"), *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Error en capa de control TS: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def execute_tool(
    repo_root: Path,
    lane: str,
    call: ToolCall,
    brain: BrainClient | None,
    changed_paths: list[str] | None = None,
    diff_lines_counter: list[int] | None = None,
) -> str:
    """Valida la llamada contra los hooks de TypeScript y ejecuta la herramienta."""
    # El modelo puede pedir herramientas que no se le ofrecieron.
    if call.name.startswith("brain_") and brain is None:
        return "[ERROR]: rsc-brain sin configurar."

    current_branch = get_current_branch(repo_root)
    hook_payload = json.dumps(
        {
            "lane": lane,
            "tool": call.name,
            "input": call.input,
            "currentBranch": current_branch,
        }
    )
    hook_decision = call_control_cli(repo_root, ["hook", hook_payload])

    if not hook_decision.get("allowed", False):
        return f"[BLOQUEADO POR HOOK]: {hook_decision.get('reason', 'Acción no permitida')}"

    if call.name == "read_file":
        target = (repo_root / call.input["path"]).resolve()
        if not str(target).startswith(str(repo_root.resolve())):
            return "[ERROR]: Ruta fuera del repositorio."
        if not target.exists():
            return f"[ERROR]: El archivo {call.input['path']} no existe."
        return target.read_text(encoding="utf-8")[:4000]

    if call.name == "write_file":
        rel_path = call.input["path"]
        content = str(call.input["content"])
        target = (repo_root / rel_path).resolve()
        if not str(target).startswith(str(repo_root.resolve())):
            return "[ERROR]: Ruta fuera del repositorio."
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

        if changed_paths is not None and rel_path not in changed_paths:
            changed_paths.append(rel_path)
        if diff_lines_counter is not None:
            diff_lines_counter[0] += len(content.splitlines())

        if rel_path.endswith((".py", ".ts")):
            sensors = run_sensors(repo_root)
            feedback = format_sensors_feedback(sensors)
            return f"[OK] Escrito {rel_path}\n[SENSORES]:\n{feedback}"
        return f"[OK] Escrito {rel_path}"

    if call.name == "run_command":
        cmd = str(call.input["command"])
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=20,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        return f"[EXIT {proc.returncode}]\n{out.strip()[:3000]}"

    if call.name == "brain_search":
        results = brain.search(str(call.input["query"]))
        return json.dumps(results, ensure_ascii=False)

    if call.name == "brain_save_journal":
        saved = brain.save_journal(
            topic=str(call.input["topic"]),
            content=str(call.input["content"]),
            kind=str(call.input.get("kind", "learning")),
            title=call.input.get("title"),
        )
        if saved:
            status = "guardado en rsc-brain"
        elif brain.auth_error:
            status = f"almacenado en buffer local (error de autenticación: {brain.auth_error})"
        else:
            status = "almacenado en buffer local (servidor offline)"
        return f"[OK] Journal {status}."

    if call.name == "brain_propose":
        res = brain.propose_wiki_update(
            slug=str(call.input["slug"]),
            title=str(call.input["title"]),
            content=str(call.input["content"]),
            reason=str(call.input.get("reason", "")),
        )
        return json.dumps(res, ensure_ascii=False)

    if call.name == "ingest_doc":
        wiki_path = ingest_inbox_document(
            repo_root,
            filename=str(call.input["filename"]),
            title=call.input.get("title"),
        )
        return f"[OK] Documento ingerido en {wiki_path.relative_to(repo_root)}"

    return f"[ERROR]: Herramienta desconocida '{call.name}'"


def agent_loop(
    task: str,
    repo_root: Path | None = None,
    mock: bool = False,
    approval_id: str | None = None,
    backend: str | None = None,
) -> dict[str, Any]:
    root = (repo_root or Path(__file__).resolve().parent.parent).resolve()
    cfg = load_config(root)

    # 1. Decisión de carril, especificación ASDD y puerta de aprobación persistente vía TypeScript
    routing = call_control_cli(root, ["route", task])
    lane = routing["lane"]
    if routing.get("requiresApproval"):
        approved = False
        if approval_id:
            check = call_control_cli(root, ["approve-check", approval_id])
            approved = bool(check.get("approved", False))

        if not approved:
            queued = call_control_cli(root, ["approve-enqueue", lane, task])
            spec = build_asdd_spec(task=task, approval_id=queued["id"])
            spec_path = save_asdd_spec(root, spec)
            return {
                "status": "awaiting_approval",
                "lane": lane,
                "approval_id": queued["id"],
                "spec_path": str(spec_path.relative_to(root)),
                "reason": routing.get("reason"),
                "answer": (
                    f"Carril {lane} activado: especificación ASDD generada ({spec_path.relative_to(root)}) "
                    f"y tarea encolada ({queued['id']}) pendiente de aprobación humana ({routing.get('reason')})."
                ),
            }

    # 2. Verificación determinista de herramientas (01-TOOLS/) y carga de checkpoint local
    tool_statuses = discover_and_verify_tools(root)
    verified_tools = [t.name for t in tool_statuses if t.verified]
    checkpoint = load_checkpoint(root, max_bytes=cfg.checkpoint_max_bytes)

    # 3. Hidratación de memoria compartida (rsc-brain) + flush de buffer + contexto local
    brain = BrainClient(buffer_dir=root / ".rsc", repo_root=root)
    use_brain = cfg.brain_enabled and brain.configured
    tools = [t for t in TOOL_SCHEMAS if use_brain or not t["name"].startswith("brain_")]
    brain_snippets: list[dict[str, Any]] = []
    if use_brain:
        brain.flush_buffer()
        brain.session_start(lane=lane)
        brain_snippets = brain.get_context(topic=task) + brain.search(task)

    system_prompt = load_system_context(
        root,
        brain_snippets=brain_snippets,
        checkpoint=checkpoint,
        verified_tools=verified_tools,
        lane=lane,
    )

    selected_backend = "mock" if mock else (backend or cfg.backend)
    llm = AnthropicAdapter(
        model=cfg.model_name,
        max_tokens=cfg.max_tokens,
        temperature=cfg.temperature,
        mock=mock,
        backend=selected_backend,
    )
    budget = BudgetTracker(max_steps=cfg.max_steps, budget_usd=cfg.budget_usd)
    messages: list[dict[str, Any]] = [{"role": "user", "content": task}]
    changed_paths: list[str] = []
    diff_lines_counter = [0]

    # 4. Bucle principal (Inner Loop) + Outer Loop (rsc risk & finding-verifier)
    for _ in range(cfg.max_steps):
        messages = compact_messages(messages, threshold_tokens=cfg.compaction_threshold_tokens)
        response = llm.chat(system_prompt=system_prompt, messages=messages, tools=tools)
        budget.record_usage(response.input_tokens, response.output_tokens)

        if response.is_final_answer:
            sensors = run_sensors(root)
            all_sensors_ok = all(s.passed for s in sensors)

            risk_payload = json.dumps(
                {
                    "task": task,
                    "lane": lane,
                    "changedPaths": changed_paths,
                    "diffLines": diff_lines_counter[0],
                }
            )
            risk_assessment = call_control_cli(root, ["risk", risk_payload])

            review_data: dict[str, Any] | None = None
            final_status = "completed"
            if cfg.enable_finding_verifier and (
                risk_assessment.get("tier", 0) >= 1 or risk_assessment.get("requiresFindingVerifier")
            ):
                task_key = hashlib.sha256(f"{lane}:{task}".encode("utf-8")).hexdigest()[:12]
                ledger = ReviewLedger(
                    root / ".rsc" / "review_ledger.json",
                    max_rounds=cfg.max_review_rounds,
                )
                candidates = collect_deterministic_findings(
                    root,
                    changed_paths=changed_paths,
                    reviewers=risk_assessment.get("reviewersRequired", []),
                )
                report = FindingVerifier().verify_batch(
                    root,
                    findings=candidates,
                    task_key=task_key,
                    ledger=ledger,
                )
                review_data = report.to_dict()
                if report.blocking:
                    final_status = "blocked_by_verifier"
                if use_brain and (report.confirmed or report.refuted):
                    brain.save_journal(
                        topic="outer-loop/review",
                        content=f"[{lane}][Tier {risk_assessment.get('tier')}] {report.summary}",
                        kind="decision",
                    )

            save_checkpoint(
                root,
                lane=lane,
                last_status=final_status if all_sensors_ok else "sensors_failed",
                max_bytes=cfg.checkpoint_max_bytes,
            )
            if use_brain:
                brain.save_session_summary(response.content[:300], lane=lane)
                brain.session_end()

            return {
                "status": final_status,
                "backend": llm.resolved_backend,
                "lane": lane,
                "steps": budget.steps_taken,
                "cost_usd": round(budget.total_cost_usd, 6),
                "verified_tools": verified_tools,
                "sensors_ok": all_sensors_ok,
                "changed_paths": changed_paths,
                "risk": risk_assessment,
                "review": review_data,
                "answer": response.content,
            }

        assistant_blocks: list[dict[str, Any]] = []
        if response.content:
            assistant_blocks.append({"type": "text", "text": response.content})
        for tc in response.tool_calls:
            assistant_blocks.append(
                {"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.input}
            )
        messages.append({"role": "assistant", "content": assistant_blocks})

        tool_results: list[dict[str, Any]] = []
        for tc in response.tool_calls:
            result_text = execute_tool(
                root,
                lane=lane,
                call=tc,
                brain=brain if use_brain else None,
                changed_paths=changed_paths,
                diff_lines_counter=diff_lines_counter,
            )
            tool_results.append(
                {"type": "tool_result", "tool_use_id": tc.id, "content": result_text}
            )
        messages.append({"role": "user", "content": tool_results})

    raise RuntimeError("Se alcanzó max_steps sin respuesta final.")


BRAIN_SETUP_HELP = """[meta-harness] rsc-brain sin configurar.
Para usar el Meta-Harness es necesario conectarlo a un rsc-brain:

  1. cp 01-TOOLS/rsc-brain/.env.example 01-TOOLS/rsc-brain/.env
  2. Rellena en 01-TOOLS/rsc-brain/.env las tres variables:
       RSC_BRAIN_URL=http://localhost:8090   (URL de tu servidor; si es remoto, https://)
       RSC_BRAIN_API_KEY=<tu token personal>
       RSC_BRAIN_ID=<slug de tu brain>
  3. Comprueba la conexión: .venv/bin/python3 01-TOOLS/rsc-brain/test_connection.py

Más detalle en 01-TOOLS/rsc-brain/CREDENTIALS.md. Sin rsc-brain solo funciona --mock."""


def main() -> int:
    parser = argparse.ArgumentParser(description="Meta-Harness Agent Loop Nivel 3 (Anthropic / Claude CLI)")
    parser.add_argument("--task", required=True, help="Instrucción o tarea para el agente")
    parser.add_argument("--mock", action="store_true", help="Ejecuta en modo simulación sin API key")
    parser.add_argument(
        "--backend",
        choices=["auto", "api", "claude-cli", "mock"],
        default=None,
        help="Backend del modelo (auto detecta API key o claude CLI)",
    )
    parser.add_argument("--approval-id", default=None, help="ID de aprobación humana (ej. apr_1)")
    args = parser.parse_args()

    if not args.mock and args.backend != "mock":
        root = Path(__file__).resolve().parent.parent
        try:
            configured = BrainClient(repo_root=root).configured
        except ValueError as exc:
            print(f"[meta-harness] {exc}", file=sys.stderr)
            return 2
        if not configured:
            print(BRAIN_SETUP_HELP, file=sys.stderr)
            return 2

    result = agent_loop(
        task=args.task,
        mock=args.mock,
        approval_id=args.approval_id,
        backend=args.backend,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
