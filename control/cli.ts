import path from "node:path";
import { ApprovalGate } from "./approval_gate.ts";
import { evaluateHook } from "./hooks.ts";
import { routeTask } from "./lane_router.ts";
import { evaluateRisk } from "./risk_evaluator.ts";
import type { HookRequest, RiskRequest } from "./types.ts";

const [, , command, ...rest] = process.argv;
const arg = rest[0] ?? "";
const arg2 = rest[1] ?? "";
const storePath = path.join(process.cwd(), ".rsc", "approvals.json");

if (command === "route") {
  const decision = routeTask(arg);
  console.log(JSON.stringify(decision));
  process.exit(0);
}

if (command === "hook") {
  const payload = JSON.parse(arg) as HookRequest;
  const decision = evaluateHook(payload);
  console.log(JSON.stringify(decision));
  process.exit(0);
}

if (command === "risk") {
  const payload = JSON.parse(arg) as RiskRequest;
  const assessment = evaluateRisk(payload);
  console.log(JSON.stringify(assessment));
  process.exit(0);
}

if (command === "approve-enqueue") {
  const gate = new ApprovalGate(storePath);
  const item = gate.enqueue(arg || "general", arg2 || "Acción de alto impacto");
  console.log(JSON.stringify(item));
  process.exit(0);
}

if (command === "approve-list") {
  const gate = new ApprovalGate(storePath);
  console.log(JSON.stringify(gate.listPending()));
  process.exit(0);
}

if (command === "approve-accept") {
  const gate = new ApprovalGate(storePath);
  const ok = gate.approve(arg);
  console.log(JSON.stringify({ id: arg, approved: ok }));
  process.exit(ok ? 0 : 1);
}

if (command === "approve-reject") {
  const gate = new ApprovalGate(storePath);
  const ok = gate.reject(arg);
  console.log(JSON.stringify({ id: arg, rejected: ok }));
  process.exit(ok ? 0 : 1);
}

if (command === "approve-check") {
  const gate = new ApprovalGate(storePath);
  console.log(JSON.stringify({ id: arg, approved: gate.isApproved(arg) }));
  process.exit(0);
}

console.error(
  "Uso: cli.ts <route|hook|risk|approve-enqueue|approve-list|approve-accept|approve-reject|approve-check> [args]"
);
process.exit(1);
