import type { HookDecision, HookRequest } from "./types.ts";

const SENSITIVE_PATTERNS = [".env", ".pem", ".key", "credentials", "id_rsa"];

const DESTRUCTIVE_COMMANDS = [
  "rm -rf",
  "git push --force",
  "git reset --hard",
  "drop table",
  "truncate table",
];

const PROTECTED_BRANCHES = new Set(["main", "master"]);

const SECRET_REGEXES: Array<{ name: string; regex: RegExp }> = [
  { name: "Anthropic API Key", regex: /sk-ant-[A-Za-z0-9_-]{10,}/ },
  { name: "AWS Access Key", regex: /AKIA[0-9A-Z]{16}/ },
  { name: "Private Key", regex: /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/ },
];

export function evaluateHook(req: HookRequest): HookDecision {
  if (req.lane === "Answer" && (req.tool === "write_file" || req.tool === "ingest_doc")) {
    return {
      allowed: false,
      reason: "El carril Answer es de solo lectura; cambia a FTD o ASDD para modificar archivos.",
    };
  }

  const targetPath = String(req.input.path ?? "").toLowerCase();
  for (const pattern of SENSITIVE_PATTERNS) {
    if (targetPath.includes(pattern)) {
      return {
        allowed: false,
        reason: `Acceso bloqueado a ruta sensible ('${pattern}'). Nunca expongas secretos.`,
      };
    }
  }

  if (req.tool === "write_file") {
    const content = String(req.input.content ?? "");
    for (const secret of SECRET_REGEXES) {
      if (secret.regex.test(content)) {
        return {
          allowed: false,
          reason: `Escritura bloqueada: se detectó un posible secreto (${secret.name}) en el contenido.`,
        };
      }
    }
  }

  if (req.tool === "run_command") {
    const cmd = String(req.input.command ?? "").toLowerCase();
    for (const dangerous of DESTRUCTIVE_COMMANDS) {
      if (cmd.includes(dangerous)) {
        return {
          allowed: false,
          reason: `Comando destructivo bloqueado ('${dangerous}'). Requiere aprobación humana explícita.`,
        };
      }
    }

    const isGitMutation = cmd.includes("git commit") || cmd.includes("git push");
    const branch = (req.currentBranch ?? "").trim().toLowerCase();
    const targetsProtected =
      PROTECTED_BRANCHES.has(branch) ||
      /\bgit\s+push\s+\S+\s+(main|master)\b/.test(cmd);

    if (isGitMutation && targetsProtected) {
      return {
        allowed: false,
        reason:
          "Operación Git bloqueada sobre rama protegida ('main'/'master'). Crea una rama de trabajo o worktree antes de hacer commit/push.",
      };
    }
  }

  return { allowed: true, reason: "OK" };
}
