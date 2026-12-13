import { execFileSync, execSync } from "node:child_process";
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

const toolName = String(event.tool_name ?? "");
const toolInput = (event.tool_input ?? {}) as Record<string, unknown>;

let mappedTool = "";
let mappedInput: Record<string, unknown> = {};

if (toolName === "Write" || toolName === "Edit" || toolName === "MultiEdit") {
  mappedTool = "write_file";
  mappedInput = {
    path: String(toolInput.file_path ?? toolInput.path ?? ""),
    content: String(toolInput.content ?? toolInput.new_string ?? ""),
  };
} else if (toolName === "Bash") {
  mappedTool = "run_command";
  mappedInput = {
    command: String(toolInput.command ?? ""),
  };
} else {
  process.exit(0);
}

let currentBranch = "";
try {
  currentBranch = execSync("git rev-parse --abbrev-ref HEAD", {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "ignore"],
    cwd: repoRoot,
  }).trim();
} catch {
  currentBranch = "";
}

let currentLane = "FTD";
const laneFile = path.join(repoRoot, ".rsc", "current_lane");
if (fs.existsSync(laneFile)) {
  const saved = fs.readFileSync(laneFile, "utf8").trim();
  if (saved === "Answer" || saved === "FTD" || saved === "ASDD") {
    currentLane = saved;
  }
}

const payload = JSON.stringify({
  lane: currentLane,
  tool: mappedTool,
  input: mappedInput,
  currentBranch,
});

const cliPath = path.join(repoRoot, "control", "cli.ts");
if (!fs.existsSync(cliPath)) {
  process.exit(0);
}

const out = execFileSync("node", ["--experimental-strip-types", cliPath, "hook", payload], {
  encoding: "utf8",
  cwd: repoRoot,
});
const decision = JSON.parse(out) as { allowed: boolean; reason: string };

if (!decision.allowed) {
  console.error(`[meta-harness hook] ${decision.reason}`);
  process.exit(2);
}

process.exit(0);
