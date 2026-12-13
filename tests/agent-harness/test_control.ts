import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { ApprovalGate } from "../../control/approval_gate.ts";
import { evaluateHook } from "../../control/hooks.ts";
import { routeTask } from "../../control/lane_router.ts";
import { evaluateRisk } from "../../control/risk_evaluator.ts";

test("routeTask clasifica preguntas como Answer sin escritura", () => {
  const res = routeTask("¿Qué hace el archivo AGENTS.md?");
  assert.equal(res.lane, "Answer");
  assert.equal(res.allowWrites, false);

  const resConsulta = routeTask("Consulta rsc-brain sobre este proyecto y resume las reglas");
  assert.equal(resConsulta.lane, "Answer");
  assert.equal(resConsulta.allowWrites, false);
});

test("routeTask clasifica cambios acotados como FTD", () => {
  const res = routeTask("Añade un test unitario para budget.py");
  assert.equal(res.lane, "FTD");
  assert.equal(res.allowWrites, true);
});

test("routeTask escala áreas críticas a ASDD con aprobación", () => {
  const res = routeTask("Actualiza el flujo de auth y migrations en Postgres");
  assert.equal(res.lane, "ASDD");
  assert.equal(res.requiresApproval, true);
});

test("evaluateHook bloquea write_file en Answer y archivos .env", () => {
  const blockAnswer = evaluateHook({
    lane: "Answer",
    tool: "write_file",
    input: { path: "README.md", content: "hola" },
  });
  assert.equal(blockAnswer.allowed, false);

  const blockEnv = evaluateHook({
    lane: "FTD",
    tool: "write_file",
    input: { path: ".env.local", content: "SECRET=123" },
  });
  assert.equal(blockEnv.allowed, false);
});

test("evaluateHook bloquea secretos en write_file y commits en rama main", () => {
  const blockSecret = evaluateHook({
    lane: "FTD",
    tool: "write_file",
    input: { path: "config.py", content: "KEY='sk-ant-api03-1234567890abcdef'" },
  });
  assert.equal(blockSecret.allowed, false);

  const blockMainCommit = evaluateHook({
    lane: "FTD",
    tool: "run_command",
    input: { command: "git commit -m 'fix'" },
    currentBranch: "main",
  });
  assert.equal(blockMainCommit.allowed, false);

  const allowFeatureCommit = evaluateHook({
    lane: "FTD",
    tool: "run_command",
    input: { command: "git commit -m 'fix'" },
    currentBranch: "feat/level-2",
  });
  assert.equal(allowFeatureCommit.allowed, true);
});

test("ApprovalGate persiste en disco y soporta approve y reject", () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "mh-gate-"));
  const storePath = path.join(tmpDir, "approvals.json");

  const gate1 = new ApprovalGate(storePath);
  const item1 = gate1.enqueue("auth", "Cambiar JWT");
  const item2 = gate1.enqueue("billing", "Actualizar webhook");
  assert.equal(gate1.listPending().length, 2);
  assert.equal(gate1.approve(item1.id), true);
  assert.equal(gate1.reject(item2.id), true);

  const gate2 = new ApprovalGate(storePath);
  assert.equal(gate2.isApproved(item1.id), true);
  assert.equal(gate2.isApproved(item2.id), false);
  assert.equal(gate2.listPending().length, 0);
});

test("evaluateRisk clasifica correctamente Tier 0, Tier 1 y Tier 2", () => {
  const tier0Answer = evaluateRisk({ task: "Lista reglas", lane: "Answer", changedPaths: [] });
  assert.equal(tier0Answer.tier, 0);
  assert.equal(tier0Answer.reviewersRequired.length, 0);
  assert.equal(tier0Answer.requiresFindingVerifier, false);

  const tier0Docs = evaluateRisk({
    task: "Actualiza documentación",
    lane: "FTD",
    changedPaths: ["02-DOCS/wiki/arquitectura.md", "README.md"],
  });
  assert.equal(tier0Docs.tier, 0);

  const tier1Code = evaluateRisk({
    task: "Mejora formato de logs",
    lane: "FTD",
    changedPaths: ["runtime/budget.py"],
    diffLines: 25,
  });
  assert.equal(tier1Code.tier, 1);
  assert.deepEqual(tier1Code.reviewersRequired, ["fresh-context-reviewer"]);
  assert.equal(tier1Code.requiresFindingVerifier, false);

  const tier2Auth = evaluateRisk({
    task: "Implementa auth con JWT",
    lane: "ASDD",
    changedPaths: ["runtime/auth_middleware.py"],
    diffLines: 60,
  });
  assert.equal(tier2Auth.tier, 2);
  assert.deepEqual(tier2Auth.reviewersRequired, ["correctness", "security", "tests"]);
  assert.equal(tier2Auth.requiresFindingVerifier, true);
});

test("routeTask trata las preguntas de estado sin '?' como Answer", () => {
  for (const prompt of [
    "ahora que falta",
    "ahora como estamos",
    "donde estamos ahora",
    "entonces que toca hacer ahora",
    "y que queda por hacer",
    "tienes acceso a github",
  ]) {
    assert.equal(routeTask(prompt).lane, "Answer", prompt);
  }
});

test("routeTask mantiene las órdenes como FTD", () => {
  for (const prompt of [
    "hazlo tu",
    "si",
    "ahora añade un test",
    "ahora que funciona súbelo",
    "manda el archivo y yo hago el resto",
    "tienes que arreglarlo",
  ]) {
    assert.equal(routeTask(prompt).lane, "FTD", prompt);
  }
});
