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

// Status questions typed without "?". The whole message must match, so orders
// that merely start the same way ("ahora que funciona súbelo") stay FTD.
const STATUS_QUESTION =
  /^(?:(?:y|ahora|entonces|pues|vale|bueno),? +)*(?:(?:que|qué) (?:falta|queda|toca)|(?:como|cómo) (?:estamos|vamos|va)|(?:donde|dónde) estamos|tienes acceso(?: a [\p{L}-]+)?)(?: (?:por hacer|hacer|ahora|ya))*$/u;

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
    STATUS_QUESTION.test(normalized) ||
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
