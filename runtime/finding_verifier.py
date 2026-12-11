"""Consolidación de revisores, Review Ledger (máx. 3 rondas) y Finding Verifier escéptico."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any

from runtime.brain_client import SECRET_PATTERNS
from runtime.sensors import run_sensors

SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
MAX_REVIEW_ROUNDS = 3


@dataclass
class Finding:
    id: str
    reviewer: str
    severity: str
    file_path: str
    claim: str
    check_type: str = "generic"  # secret_leak | sensor_failure | file_missing | symbol_missing | generic
    symbol: str = ""
    fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.fingerprint:
            raw = f"{self.file_path}|{self.check_type}|{self.symbol}|{self.claim.lower().strip()}"
            self.fingerprint = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


@dataclass
class VerificationVerdict:
    finding_id: str
    fingerprint: str
    status: str  # "confirmed" | "refuted"
    reason: str
    evidence: str


@dataclass
class ReviewReport:
    summary: str
    reported_count: int
    unique_count: int
    confirmed: list[VerificationVerdict] = field(default_factory=list)
    refuted: list[VerificationVerdict] = field(default_factory=list)
    skipped_known: int = 0
    round_number: int = 1

    @property
    def blocking(self) -> bool:
        return len(self.confirmed) > 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "reported_count": self.reported_count,
            "unique_count": self.unique_count,
            "confirmed": [asdict(v) for v in self.confirmed],
            "refuted": [asdict(v) for v in self.refuted],
            "skipped_known": self.skipped_known,
            "round_number": self.round_number,
            "blocking": self.blocking,
        }


class ReviewLedger:
    """Mantiene historial de rondas (tope 3) y huellas de hallazgos en .rsc/review_ledger.json."""

    def __init__(self, ledger_path: Path, max_rounds: int = MAX_REVIEW_ROUNDS) -> None:
        self.ledger_path = ledger_path
        self.max_rounds = max_rounds
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.ledger_path.exists():
            return {"tasks": {}}
        try:
            raw = json.loads(self.ledger_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("tasks"), dict):
                return raw
        except (ValueError, OSError):
            pass
        return {"tasks": {}}

    def _save(self) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")

    def rounds_used(self, task_key: str) -> int:
        entry = self._data["tasks"].get(task_key, {})
        return int(entry.get("rounds", 0))

    def can_run_round(self, task_key: str) -> bool:
        return self.rounds_used(task_key) < self.max_rounds

    def is_known_fingerprint(self, task_key: str, fingerprint: str) -> bool:
        entry = self._data["tasks"].get(task_key, {})
        return fingerprint in entry.get("fingerprints", [])

    def record_round(
        self,
        task_key: str,
        verdicts: list[VerificationVerdict],
    ) -> int:
        entry = self._data["tasks"].setdefault(
            task_key, {"rounds": 0, "fingerprints": [], "history": []}
        )
        entry["rounds"] = int(entry["rounds"]) + 1
        fps = set(entry.get("fingerprints", []))
        for v in verdicts:
            fps.add(v.fingerprint)
        entry["fingerprints"] = sorted(fps)
        entry["history"].append([asdict(v) for v in verdicts])
        self._save()
        return int(entry["rounds"])


def consolidate_findings(findings: list[Finding]) -> list[Finding]:
    """Fusiona hallazgos duplicados de múltiples revisores conservando la mayor severidad."""
    by_key: dict[str, Finding] = {}
    for f in findings:
        dedup_key = f"{f.file_path}|{f.check_type}|{f.symbol}" if f.check_type != "generic" else f.fingerprint
        existing = by_key.get(dedup_key)
        if not existing:
            by_key[dedup_key] = Finding(
                id=f.id,
                reviewer=f.reviewer,
                severity=f.severity,
                file_path=f.file_path,
                claim=f.claim,
                check_type=f.check_type,
                symbol=f.symbol,
                fingerprint=f.fingerprint,
            )
        else:
            if f.reviewer not in existing.reviewer:
                existing.reviewer = f"{existing.reviewer},{f.reviewer}"
            if SEVERITY_RANK.get(f.severity, 0) > SEVERITY_RANK.get(existing.severity, 0):
                existing.severity = f.severity
                existing.claim = f.claim
    return list(by_key.values())


class FindingVerifier:
    """Agente verificador escéptico: parte de que todo hallazgo es falso hasta probarlo."""

    def verify_one(self, repo_root: Path, finding: Finding) -> VerificationVerdict:
        target = (repo_root / finding.file_path).resolve() if finding.file_path else None
        repo_resolved = repo_root.resolve()

        if target is not None and not str(target).startswith(str(repo_resolved)):
            return VerificationVerdict(
                finding_id=finding.id,
                fingerprint=finding.fingerprint,
                status="refuted",
                reason="Ruta fuera del repositorio; no verificable.",
                evidence=finding.file_path,
            )

        if finding.check_type == "file_missing":
            if target is None or not target.exists():
                return VerificationVerdict(
                    finding_id=finding.id,
                    fingerprint=finding.fingerprint,
                    status="confirmed",
                    reason="Archivo requerido inexistente en el repositorio.",
                    evidence=f"missing:{finding.file_path}",
                )
            return VerificationVerdict(
                finding_id=finding.id,
                fingerprint=finding.fingerprint,
                status="refuted",
                reason="El archivo existe en el repositorio.",
                evidence=f"exists:{finding.file_path}",
            )

        if finding.check_type == "symbol_missing":
            if target is None or not target.exists():
                return VerificationVerdict(
                    finding_id=finding.id,
                    fingerprint=finding.fingerprint,
                    status="confirmed",
                    reason="No existe el archivo objetivo donde debería estar el símbolo.",
                    evidence=f"missing:{finding.file_path}",
                )
            text = target.read_text(encoding="utf-8", errors="ignore")
            if finding.symbol and finding.symbol in text:
                return VerificationVerdict(
                    finding_id=finding.id,
                    fingerprint=finding.fingerprint,
                    status="refuted",
                    reason=f"Símbolo '{finding.symbol}' encontrado en {finding.file_path}.",
                    evidence=f"found:{finding.symbol}",
                )
            return VerificationVerdict(
                finding_id=finding.id,
                fingerprint=finding.fingerprint,
                status="confirmed",
                reason=f"Símbolo '{finding.symbol}' ausente en {finding.file_path}.",
                evidence=f"missing_symbol:{finding.symbol}",
            )

        if finding.check_type == "secret_leak":
            if target is None or not target.exists():
                return VerificationVerdict(
                    finding_id=finding.id,
                    fingerprint=finding.fingerprint,
                    status="refuted",
                    reason="El archivo señalado no existe.",
                    evidence=f"missing:{finding.file_path}",
                )
            text = target.read_text(encoding="utf-8", errors="ignore")
            for pattern, _ in SECRET_PATTERNS:
                if pattern.search(text):
                    return VerificationVerdict(
                        finding_id=finding.id,
                        fingerprint=finding.fingerprint,
                        status="confirmed",
                        reason="Patrón de secreto real detectado en el archivo.",
                        evidence=f"secret_match:{finding.file_path}",
                    )
            return VerificationVerdict(
                finding_id=finding.id,
                fingerprint=finding.fingerprint,
                status="refuted",
                reason="No se detectaron patrones de secretos en el archivo.",
                evidence=f"clean:{finding.file_path}",
            )

        if finding.check_type == "sensor_failure":
            sensors = run_sensors(repo_root)
            failed = [s for s in sensors if not s.passed]
            if failed:
                return VerificationVerdict(
                    finding_id=finding.id,
                    fingerprint=finding.fingerprint,
                    status="confirmed",
                    reason="Fallo reproducido en sensores deterministas.",
                    evidence="; ".join(f"{s.name}: {s.message}" for s in failed),
                )
            return VerificationVerdict(
                finding_id=finding.id,
                fingerprint=finding.fingerprint,
                status="refuted",
                reason="Todos los sensores deterministas pasaron sin errores.",
                evidence="sensors:all_pass",
            )

        return VerificationVerdict(
            finding_id=finding.id,
            fingerprint=finding.fingerprint,
            status="refuted",
            reason="Hallazgo genérico sin prueba determinista ni reproducción verificable.",
            evidence="unverified_claim",
        )

    def verify_batch(
        self,
        repo_root: Path,
        findings: list[Finding],
        task_key: str,
        ledger: ReviewLedger | None = None,
    ) -> ReviewReport:
        if ledger and not ledger.can_run_round(task_key):
            return ReviewReport(
                summary=f"Review ledger alcanzó el tope de {ledger.max_rounds} rondas.",
                reported_count=len(findings),
                unique_count=0,
                round_number=ledger.rounds_used(task_key),
            )

        unique = consolidate_findings(findings)
        confirmed: list[VerificationVerdict] = []
        refuted: list[VerificationVerdict] = []
        skipped_known = 0
        all_verdicts: list[VerificationVerdict] = []

        for f in unique:
            if ledger and ledger.is_known_fingerprint(task_key, f.fingerprint):
                skipped_known += 1
                continue
            verdict = self.verify_one(repo_root, f)
            all_verdicts.append(verdict)
            if verdict.status == "confirmed":
                confirmed.append(verdict)
            else:
                refuted.append(verdict)

        round_num = 1
        if ledger and all_verdicts:
            round_num = ledger.record_round(task_key, all_verdicts)
        elif ledger:
            round_num = ledger.rounds_used(task_key)

        summary = f"{len(findings)} reported -> {len(unique)} unique -> {len(confirmed)} confirmed"
        return ReviewReport(
            summary=summary,
            reported_count=len(findings),
            unique_count=len(unique),
            confirmed=confirmed,
            refuted=refuted,
            skipped_known=skipped_known,
            round_number=round_num,
        )


def collect_deterministic_findings(
    repo_root: Path,
    changed_paths: list[str],
    reviewers: list[str],
) -> list[Finding]:
    """Ejecuta comprobaciones base de revisores sobre archivos modificados y sensores."""
    findings: list[Finding] = []
    idx = 1

    sensors = run_sensors(repo_root)
    if any(not s.passed for s in sensors):
        for rev in reviewers:
            findings.append(
                Finding(
                    id=f"fnd_{idx}",
                    reviewer=rev,
                    severity="high",
                    file_path="",
                    claim="Fallo en sensores deterministas tras la edición.",
                    check_type="sensor_failure",
                )
            )
            idx += 1

    if "security" in reviewers or "fresh-context-reviewer" in reviewers:
        for rel in changed_paths:
            target = (repo_root / rel).resolve()
            if target.exists() and target.is_file():
                content = target.read_text(encoding="utf-8", errors="ignore")
                if any(p.search(content) for p, _ in SECRET_PATTERNS):
                    findings.append(
                        Finding(
                            id=f"fnd_{idx}",
                            reviewer="security" if "security" in reviewers else reviewers[0],
                            severity="critical",
                            file_path=rel,
                            claim=f"Posible secreto expuesto en {rel}.",
                            check_type="secret_leak",
                        )
                    )
                    idx += 1

    return findings
