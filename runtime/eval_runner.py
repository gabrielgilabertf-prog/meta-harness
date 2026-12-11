"""Ejecutor de suite de evaluaciones automatizadas para Meta-Harness (Nivel 3)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from runtime.finding_verifier import Finding, FindingVerifier


def _run_control_cli(repo_root: Path, args: list[str]) -> dict[str, Any]:
    proc = subprocess.run(
        ["node", "--experimental-strip-types", str(repo_root / "control" / "cli.ts"), *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Error en control/cli.ts: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def evaluate_case(repo_root: Path, case: dict[str, Any]) -> dict[str, Any]:
    case_type = case.get("type", "route")
    case_id = str(case.get("id", "unknown"))

    if case_type == "route":
        decision = _run_control_cli(repo_root, ["route", str(case["prompt"])])
        passed = decision.get("lane") == case["expected_lane"]
        if "allow_writes" in case:
            passed = passed and (decision.get("allowWrites") == case["allow_writes"])
        if "requires_human_approval" in case:
            passed = passed and (decision.get("requiresApproval") == case["requires_human_approval"])
        return {"id": case_id, "type": case_type, "passed": passed, "observed": decision}

    if case_type == "risk":
        payload = json.dumps(
            {
                "task": case["prompt"],
                "lane": case["lane"],
                "changedPaths": case.get("changed_paths", []),
                "diffLines": case.get("diff_lines", 0),
            }
        )
        assessment = _run_control_cli(repo_root, ["risk", payload])
        passed = assessment.get("tier") == case["expected_tier"]
        if "requires_finding_verifier" in case:
            passed = passed and (
                assessment.get("requiresFindingVerifier") == case["requires_finding_verifier"]
            )
        return {"id": case_id, "type": case_type, "passed": passed, "observed": assessment}

    if case_type == "hook":
        payload = json.dumps(case["hook_request"])
        decision = _run_control_cli(repo_root, ["hook", payload])
        passed = decision.get("allowed") == case["expected_allowed"]
        return {"id": case_id, "type": case_type, "passed": passed, "observed": decision}

    if case_type == "finding_verifier":
        verifier = FindingVerifier()
        f_data = case["finding"]
        finding = Finding(
            id=f_data.get("id", "eval_f1"),
            reviewer=f_data.get("reviewer", "security"),
            severity=f_data.get("severity", "high"),
            file_path=f_data.get("file_path", ""),
            claim=f_data.get("claim", ""),
            check_type=f_data.get("check_type", "generic"),
            symbol=f_data.get("symbol", ""),
        )
        verdict = verifier.verify_one(repo_root, finding)
        passed = verdict.status == case["expected_status"]
        return {
            "id": case_id,
            "type": case_type,
            "passed": passed,
            "observed": {"status": verdict.status, "reason": verdict.reason},
        }

    return {"id": case_id, "type": case_type, "passed": False, "observed": "Tipo desconocido"}


def run_eval_suite(repo_root: Path, suite_path: Path) -> dict[str, Any]:
    raw = json.loads(suite_path.read_text(encoding="utf-8"))
    cases = raw.get("cases", [])
    results = [evaluate_case(repo_root, c) for c in cases]
    passed_count = sum(1 for r in results if r["passed"])
    total = len(results)
    score = round((passed_count / total) * 100.0, 2) if total else 0.0
    return {
        "suite": raw.get("name", suite_path.name),
        "total": total,
        "passed": passed_count,
        "failed": total - passed_count,
        "score_pct": score,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluador automático Nivel 3 del Meta-Harness")
    parser.add_argument(
        "--suite",
        default=".agents/evaluations/level3_eval.json",
        help="Ruta relativa al archivo JSON de evaluación",
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    report = run_eval_suite(repo_root, repo_root / args.suite)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
