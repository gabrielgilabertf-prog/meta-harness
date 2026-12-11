import { execFileSync, execSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const rawInput = fs.readFileSync(0, "utf8").trim();
if (!rawInput) {
  process.exit(0);
}

let event;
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
  }).trim();
} catch {
  currentBranch = "";
}

const payload = JSON.stringify({
  lane: "FTD",
  tool: mappedTool,
  input: mappedInput,
  currentBranch,
});

const cliPath = path.join(process.cwd(), "control", "cli.ts");
if (!fs.existsSync(cliPath)) {
  process.exit(0);
}

const out = execFileSync("node", ["--experimental-strip-types", cliPath, "hook", payload], {
  encoding: "utf8",
});
const decision = JSON.parse(out);

if (!decision.allowed) {
  console.error(`[meta-harness hook] ${decision.reason}`);
  process.exit(2);
}

process.exit(0);
