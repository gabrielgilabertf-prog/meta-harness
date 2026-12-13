import { execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const repoRoot = process.env.CLAUDE_PROJECT_DIR || path.resolve(import.meta.dirname, "..");

let branch = "sin-git";
try {
  branch = execSync("git rev-parse --abbrev-ref HEAD", {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "ignore"],
    cwd: repoRoot,
  }).trim();
} catch {
  branch = "sin-git";
}

const isProtected = branch === "main" || branch === "master";
const wikiIndex = path.join(repoRoot, "02-DOCS", "wiki", "index.md");
const hasWiki = fs.existsSync(wikiIndex);

const lines = [
  `[meta-harness SessionStart] Rama actual: ${branch}${isProtected ? " (PROTEGIDA: crea una rama antes de hacer commits)" : ""}`,
  hasWiki
    ? "[meta-harness] Consulta 02-DOCS/wiki/index.md y rsc-brain (mem_context / mem_search) antes de tomar decisiones."
    : "[meta-harness] Consulta rsc-brain (mem_context / mem_search) antes de tomar decisiones.",
  "[meta-harness] Frontera de producto: implementa la app en src/ y los tests en tests/app/.",
];

console.log(lines.join("\n"));
process.exit(0);
