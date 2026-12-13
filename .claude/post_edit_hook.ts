import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const repoRoot = process.env.CLAUDE_PROJECT_DIR || path.resolve(import.meta.dirname, "..");

const rawInput = fs.readFileSync(0, "utf8").trim();
if (!rawInput) {
  process.exit(0);
}

let event: Record<string, unknown>;
try {
  event = JSON.parse(rawInput);
} catch {
  process.exit(0);
}

const toolInput = (event.tool_input ?? {}) as Record<string, unknown>;
const filePath = String(toolInput.file_path ?? toolInput.path ?? "");

if (!filePath.endsWith(".py") && !filePath.endsWith(".ts")) {
  process.exit(0);
}

const sensorsPath = path.join(repoRoot, "runtime", "sensors.py");
if (!fs.existsSync(sensorsPath)) {
  process.exit(0);
}

try {
  const out = execFileSync("python3", ["-m", "runtime.sensors"], {
    encoding: "utf8",
    cwd: repoRoot,
    stdio: ["ignore", "pipe", "pipe"],
  });
  console.log(`[meta-harness sensors] ${out.trim()}`);
} catch (err: unknown) {
  const msg = err instanceof Error ? err.message : String(err);
  console.error(`[meta-harness sensors FAIL] Revisa los errores antes de continuar:\n${msg}`);
  // PostToolUse informativo (no bloqueante, pero visible para que Claude corrija al instante)
}

process.exit(0);
