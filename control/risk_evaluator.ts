import type { RiskAssessment, RiskRequest } from "./types.ts";

const TIER2_PATH_MARKERS = [
  "auth",
  "billing",
  "ci",
  ".github/workflows",
  "migrations",
  ".env",
  "secret",
  "credential",
  "approval_gate",
  "hooks",
];

const TIER2_TASK_KEYWORDS = [
  "auth",
  "autenticacion",
  "autenticación",
  "jwt",
  "billing",
  "facturacion",
  "facturación",
  "pago",
  "stripe",
  "ci/cd",
  "workflow",
  "migracion",
  "migración",
  "migration",
  "schema",
  "secret",
];

const DOC_ONLY_EXTENSIONS = [".md", ".txt", ".rst", ".json", ".yaml", ".yml"];

function isDocOnlyPath(filePath: string): boolean {
  const lower = filePath.toLowerCase();
  if (lower.startsWith("02-docs/") || lower.startsWith("docs/")) {
    return true;
  }
  return DOC_ONLY_EXTENSIONS.some((ext) => lower.endsWith(ext));
}

export function evaluateRisk(req: RiskRequest): RiskAssessment {
  const reasons: string[] = [];
  const changedPaths = req.changedPaths ?? [];
  const taskLower = (req.task ?? "").toLowerCase();
  const diffLines = req.diffLines ?? 0;

  if (req.lane === "Answer" && changedPaths.length === 0) {
    return {
      tier: 0,
      reasons: ["Carril Answer de solo lectura sin cambios en disco."],
      reviewersRequired: [],
      requiresFindingVerifier: false,
    };
  }

  for (const p of changedPaths) {
    const pLower = p.toLowerCase();
    for (const marker of TIER2_PATH_MARKERS) {
      if (pLower.includes(marker)) {
        reasons.push(`Ruta crítica modificada ('${p}' coincide con '${marker}').`);
      }
    }
  }

  for (const kw of TIER2_TASK_KEYWORDS) {
    if (taskLower.includes(kw)) {
      reasons.push(`Tarea de alto impacto ('${kw}').`);
    }
  }

  if (req.lane === "ASDD") {
    reasons.push("Carril ASDD activado: requiere revisión adversarial.");
  }

  if (diffLines > 200) {
    reasons.push(`Cambio extenso (${diffLines} líneas > 200).`);
  }

  if (reasons.length > 0) {
    return {
      tier: 2,
      reasons,
      reviewersRequired: ["correctness", "security", "tests"],
      requiresFindingVerifier: true,
    };
  }

  if (changedPaths.length > 0 && changedPaths.every(isDocOnlyPath)) {
    return {
      tier: 0,
      reasons: ["Solo cambios en documentación o configuración declarativa."],
      reviewersRequired: [],
      requiresFindingVerifier: false,
    };
  }

  return {
    tier: 1,
    reasons: ["Cambio ordinario de código en el repositorio."],
    reviewersRequired: ["fresh-context-reviewer"],
    requiresFindingVerifier: false,
  };
}
