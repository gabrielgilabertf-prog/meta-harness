import type { RouteDecision } from "./types.ts";

const HIGH_IMPACT_KEYWORDS = [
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
];

const READONLY_PREFIXES = [
  "que ",
  "qué ",
  "como ",
  "cómo ",
  "cual ",
  "cuál ",
  "explica",
  "lista",
  "resume",
  "analiza",
  "compara",
  "audita",
  "consulta ",
  "busca ",
  "ping",
];

export function routeTask(task: string): RouteDecision {
  const normalized = task.trim().toLowerCase();

  for (const keyword of HIGH_IMPACT_KEYWORDS) {
    if (normalized.includes(keyword)) {
      return {
        lane: "ASDD",
        allowWrites: true,
        requiresApproval: true,
        reason: `Detectada área de alto impacto ('${keyword}'); requiere especificación ASDD aprobada.`,
      };
    }
  }

  const isReadonlyQuestion =
    normalized.startsWith("¿") ||
    normalized.endsWith("?") ||
    READONLY_PREFIXES.some((prefix) => normalized.startsWith(prefix));

  if (isReadonlyQuestion) {
    return {
      lane: "Answer",
      allowWrites: false,
      requiresApproval: false,
      reason: "Consulta de lectura/análisis; escritura en disco bloqueada.",
    };
  }

  return {
    lane: "FTD",
    allowWrites: true,
    requiresApproval: false,
    reason: "Cambio acotado; habilitado carril Fast-Track Development con sensores.",
  };
}
