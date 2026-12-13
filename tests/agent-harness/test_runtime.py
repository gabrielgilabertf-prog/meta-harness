"""Pruebas unitarias y de integración del Meta-Harness Nivel 3 (runtime/ + control/)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from runtime.agent_loop import agent_loop, call_control_cli, execute_tool
from runtime.anthropic_client import AnthropicAdapter, ToolCall
from runtime.asdd_spec import load_asdd_spec
from runtime.brain_client import BrainClient, load_dotenv_files, redact_secrets, validate_brain_url
from runtime.budget import AgentBudgetExceeded, BudgetTracker
from runtime.checkpoint import load_checkpoint, save_checkpoint
from runtime.context_manager import compact_messages, load_system_context
from runtime.docs_manager import ingest_inbox_document
from runtime.eval_runner import run_eval_suite
from runtime.finding_verifier import (
    Finding,
    FindingVerifier,
    ReviewLedger,
    consolidate_findings,
)
from runtime.tool_registry import discover_and_verify_tools


REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class RuntimeLevel3Tests(unittest.TestCase):
    def test_budget_enforces_limit(self) -> None:
        tracker = BudgetTracker(max_steps=3, budget_usd=0.001)
        with self.assertRaises(AgentBudgetExceeded):
            tracker.record_usage(input_tokens=5000, output_tokens=5000)

    def test_context_compaction_triggers_above_threshold(self) -> None:
        messages = [{"role": "user", "content": "x" * 2000} for _ in range(12)]
        compacted = compact_messages(messages, threshold_tokens=100, keep_last=4)
        self.assertEqual(len(compacted), 6)
        self.assertIn("compactado", compacted[1]["content"])

    def test_tool_registry_verifies_sqlite_readonly(self) -> None:
        statuses = {s.name: s for s in discover_and_verify_tools(REPO_ROOT)}
        self.assertIn("sqlite-readonly", statuses)
        self.assertTrue(statuses["sqlite-readonly"].verified)

    def test_checkpoint_respects_4096_byte_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            ckpt = save_checkpoint(tmp_root, lane="FTD", last_status="completed", max_bytes=4096)
            self.assertLessEqual(ckpt.stat().st_size, 4096)
            loaded = load_checkpoint(tmp_root)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["lane"], "FTD")

    def test_docs_manager_ingests_inbox_to_raw_and_wiki(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "02-DOCS" / "inbox").mkdir(parents=True)
            (tmp_root / "02-DOCS" / "inbox" / "arquitectura-nivel2.md").write_text(
                "Contenido de prueba sobre Nivel 2.", encoding="utf-8"
            )
            wiki_file = ingest_inbox_document(tmp_root, "arquitectura-nivel2.md")
            self.assertTrue((tmp_root / "02-DOCS" / "raw" / "arquitectura-nivel2.md").exists())
            self.assertTrue(wiki_file.exists())
            self.assertIn("source_raw:", wiki_file.read_text(encoding="utf-8"))
            self.assertIn("arquitectura-nivel2.md", (tmp_root / "02-DOCS" / "wiki" / "index.md").read_text())

    def test_brain_client_redacts_secrets_and_buffers_offline(self) -> None:
        sample_cred = "token=" + "sample_value_987654"
        cleaned = redact_secrets(f"Configurar {sample_cred} en entorno")
        self.assertNotIn("sample_value_987654", cleaned)
        self.assertIn("[REDACTED]", cleaned)

        with tempfile.TemporaryDirectory() as tmp:
            client = BrainClient(base_url="http://localhost:59999", buffer_dir=Path(tmp))
            ok = client.save_journal("auth/test", f"Usando {sample_cred}")
            self.assertFalse(ok)
            buf = (Path(tmp) / "brain_journal_buffer.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("sample_value_987654", buf)
            res = client.propose_wiki_update(
                slug="auth-jwt",
                title="Auth JWT",
                content="Regla de tokens",
                links=[{"type": "depends_on", "target": "security-baseline"}],
            )
            self.assertEqual(res["status"], "buffered_locally")
    
    def test_brain_client_saves_notes_with_a_type_the_server_accepts(self) -> None:
        import httpx

        sent: list[str] = []

        def fake_post(url: str, *args, **kwargs):
            sent.append(kwargs["json"]["type"])
            return httpx.Response(201, json={"id": "ent_1"})

        with patch("runtime.brain_client.httpx.post", side_effect=fake_post):
            client = BrainClient(base_url="http://localhost:8090", brain_id="mine")
            client.save_journal("topic", "default type")
            client.save_journal("topic", "old name", kind="lesson")
            client.save_journal("topic", "kept type", kind="decision")
        self.assertEqual(sent, ["learning", "learning", "decision"])
        
    def test_brain_client_handles_non_json_200_responses(self) -> None:
        import httpx

        def fake_get(url: str, *args, **kwargs):
            return httpx.Response(200, text="<html><body>rsc-brain UI</body></html>")

        def fake_post(url: str, *args, **kwargs):
            return httpx.Response(200, text="")

        with tempfile.TemporaryDirectory() as tmp, patch(
            "runtime.brain_client.httpx.get", side_effect=fake_get
        ), patch("runtime.brain_client.httpx.post", side_effect=fake_post):
            client = BrainClient(base_url="http://localhost:8090", brain_id="mine", buffer_dir=Path(tmp))
            self.assertEqual(client.get_context(), [])
            self.assertEqual(client.search("AGENTS"), [])
            self.assertEqual(client.session_start("Answer")["status"], "offline_fallback")

    def test_unconfigured_install_never_touches_brain(self) -> None:
        ignore = shutil.ignore_patterns(".git", ".rsc", ".venv", ".env", "__pycache__")
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {}, clear=False) as env:
            for key in ("RSC_BRAIN_URL", "RSC_BRAIN_API_KEY", "RSC_BRAIN_ID"):
                env.pop(key, None)
            tmp_root = Path(tmp) / "repo"
            shutil.copytree(REPO_ROOT, tmp_root, ignore=ignore)

            client = BrainClient(repo_root=tmp_root)
            self.assertFalse(client.configured)
            self.assertEqual((client.base_url, client.brain_id), ("", ""))

            offered: list[str] = []
            original_chat = AnthropicAdapter.chat

            def spy_chat(adapter, *args, **kwargs):
                offered.extend(tool["name"] for tool in kwargs["tools"])
                return original_chat(adapter, *args, **kwargs)

            with patch.object(AnthropicAdapter, "chat", spy_chat), patch(
                "runtime.brain_client.httpx.get", side_effect=AssertionError("HTTP GET")
            ), patch("runtime.brain_client.httpx.post", side_effect=AssertionError("HTTP POST")):
                result = agent_loop(task="Explica qué reglas hay en AGENTS.md", repo_root=tmp_root, mock=True)

            self.assertEqual(result["status"], "completed")
            self.assertIn("read_file", offered)
            self.assertEqual([name for name in offered if name.startswith("brain_")], [])
            self.assertFalse((tmp_root / ".rsc" / "brain_journal_buffer.jsonl").exists())
            self.assertNotIn("rsc-brain", result["verified_tools"])

    def test_configured_brain_comes_from_dotenv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {}, clear=True):
            env_dir = Path(tmp) / "01-TOOLS" / "rsc-brain"
            env_dir.mkdir(parents=True)
            (env_dir / ".env").write_text(
                "RSC_BRAIN_URL=https://brain.example.com\nRSC_BRAIN_API_KEY=tok_test_123456\nRSC_BRAIN_ID=team\n",
                encoding="utf-8",
            )
            client = BrainClient(repo_root=Path(tmp))
            self.assertTrue(client.configured)
            self.assertEqual((client.base_url, client.brain_id), ("https://brain.example.com", "team"))

    def test_cli_requires_brain_and_explains_env_setup(self) -> None:
        ignore = shutil.ignore_patterns(".git", ".rsc", ".venv", ".env", "__pycache__")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp) / "repo"
            shutil.copytree(REPO_ROOT, tmp_root, ignore=ignore)
            env = {
                k: v for k, v in os.environ.items()
                if not k.startswith("RSC_BRAIN_") and k != "ANTHROPIC_API_KEY"
            }
            env["PYTHONPATH"] = str(tmp_root)

            def run(*args: str) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [sys.executable, "-m", "runtime.agent_loop", "--task", "Explica AGENTS.md", *args],
                    cwd=str(tmp_root), env=env, capture_output=True, text=True,
                )

            refused = run("--backend", "api")
            self.assertEqual(refused.returncode, 2)
            self.assertEqual(refused.stdout, "")
            for expected in (
                "es necesario conectarlo a un rsc-brain",
                "01-TOOLS/rsc-brain/.env",
                "RSC_BRAIN_URL=",
                "RSC_BRAIN_API_KEY=",
                "RSC_BRAIN_ID=",
            ):
                self.assertIn(expected, refused.stderr)
            self.assertFalse((tmp_root / ".rsc").exists())

            self.assertEqual(run("--mock").returncode, 0)

            env.update(RSC_BRAIN_URL="http://nas.local:8090", RSC_BRAIN_API_KEY="tok_test", RSC_BRAIN_ID="team")
            invalid = run("--backend", "api")
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("debe usar HTTPS", invalid.stderr)
            self.assertNotIn("Traceback", invalid.stderr)

    def test_brain_tools_do_nothing_without_brain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch(
            "runtime.brain_client.httpx.get", side_effect=AssertionError("HTTP GET")
        ), patch("runtime.brain_client.httpx.post", side_effect=AssertionError("HTTP POST")):
            for name, payload in (
                ("brain_search", {"query": "x"}),
                ("brain_save_journal", {"topic": "t", "content": "c"}),
                ("brain_propose", {"slug": "s", "title": "t", "content": "c"}),
            ):
                call = ToolCall(id="1", name=name, input=payload)
                result = execute_tool(REPO_ROOT, lane="FTD", call=call, brain=None)
                self.assertIn("rsc-brain sin configurar", result)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_invalid_url_with_partial_config_does_not_crash(self) -> None:
        for url in ("http://nas.local:8090", "brain.example.com", "   "):
            with patch.dict("os.environ", {"RSC_BRAIN_URL": url}, clear=True):
                client = BrainClient()
                self.assertFalse(client.configured)
                self.assertEqual(client.base_url, "")
        full = {"RSC_BRAIN_URL": "http://nas.local:8090", "RSC_BRAIN_API_KEY": "tok_test", "RSC_BRAIN_ID": "team"}
        with patch.dict("os.environ", full, clear=True), self.assertRaises(ValueError):
            BrainClient()

    def test_context_loads_rules_and_skills_catalog(self) -> None:
        ctx = load_system_context(REPO_ROOT, verified_tools=["sqlite-readonly"])
        self.assertIn("Reglas Acotadas", ctx)
        self.assertIn("ftd-workflow", ctx)
        self.assertIn("asdd-outer-loop", ctx)
        self.assertIn("sqlite-readonly", ctx)

    def test_agent_loop_mock_end_to_end(self) -> None:
        result = agent_loop(task="Explica qué reglas hay en AGENTS.md", repo_root=REPO_ROOT, mock=True)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["backend"], "mock")
        self.assertEqual(result["lane"], "Answer")
        self.assertEqual(result["risk"]["tier"], 0)
        self.assertTrue(result["sensors_ok"])
        self.assertIn("sqlite-readonly", result["verified_tools"])

    def test_agent_loop_asdd_approval_and_spec_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp) / "repo"
            shutil.copytree(REPO_ROOT, tmp_root, ignore=shutil.ignore_patterns(".rsc", "__pycache__"))

            blocked = agent_loop(task="Implementa auth con JWT", repo_root=tmp_root, mock=True)
            self.assertEqual(blocked["status"], "awaiting_approval")
            apr_id = blocked["approval_id"]
            self.assertIn("spec_path", blocked)

            spec = load_asdd_spec(tmp_root, apr_id)
            self.assertIsNotNone(spec)
            self.assertIn("JWT", spec.task)

            call_control_cli(tmp_root, ["approve-accept", apr_id])
            approved_res = agent_loop(
                task="Implementa auth con JWT",
                repo_root=tmp_root,
                mock=True,
                approval_id=apr_id,
            )
            self.assertEqual(approved_res["status"], "completed")
            self.assertEqual(approved_res["lane"], "ASDD")
            self.assertEqual(approved_res["risk"]["tier"], 2)
            self.assertIsNotNone(approved_res["review"])
            self.assertFalse(approved_res["review"]["blocking"])

    def test_auto_backend_prefers_claude_cli_without_api_key(self) -> None:
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": ""}, clear=False), patch(
            "runtime.anthropic_client.shutil.which", return_value="/usr/local/bin/claude"
        ):
            adapter = AnthropicAdapter(backend="auto", mock=False)
            self.assertEqual(adapter.resolved_backend, "claude-cli")

    def test_agent_loop_with_claude_cli_backend(self) -> None:
        cli_turns = iter(
            [
                json.dumps(
                    {
                        "result": json.dumps(
                            {
                                "thought": "Leo AGENTS.md antes de responder.",
                                "tool_calls": [
                                    {"name": "read_file", "input": {"path": "AGENTS.md"}}
                                ],
                                "final_answer": None,
                            }
                        ),
                        "usage": {"input_tokens": 180, "output_tokens": 45},
                    }
                ),
                json.dumps(
                    {
                        "result": json.dumps(
                            {
                                "thought": "Ya tengo las reglas.",
                                "tool_calls": [],
                                "final_answer": "Reglas leídas vía Claude Code CLI.",
                            }
                        ),
                        "usage": {"input_tokens": 220, "output_tokens": 60},
                    }
                ),
            ]
        )

        real_run = subprocess.run

        def fake_run(cmd, *args, **kwargs):
            if isinstance(cmd, list) and cmd and str(cmd[0]).endswith("claude"):
                return subprocess.CompletedProcess(
                    args=cmd,
                    returncode=0,
                    stdout=next(cli_turns),
                    stderr="",
                )
            return real_run(cmd, *args, **kwargs)

        with patch(
            "runtime.anthropic_client.shutil.which", return_value="/usr/local/bin/claude"
        ), patch("runtime.anthropic_client.subprocess.run", side_effect=fake_run):
            result = agent_loop(
                task="Lista las reglas de AGENTS.md",
                repo_root=REPO_ROOT,
                backend="claude-cli",
            )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["backend"], "claude-cli")
        self.assertEqual(result["lane"], "Answer")
        self.assertEqual(result["steps"], 2)
        self.assertTrue(result["sensors_ok"])
        self.assertIn("Claude Code CLI", result["answer"])

    def test_finding_verifier_consolidates_refutes_and_caps_rounds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            leaky = tmp_root / "app.py"
            leaky.write_text('API_KEY = "sk-ant-api03-1234567890abcdef"\n', encoding="utf-8")
            clean = tmp_root / "clean.py"
            clean.write_text("VALUE = 42\n", encoding="utf-8")

            findings = [
                Finding(
                    id="f1",
                    reviewer="security",
                    severity="high",
                    file_path="app.py",
                    claim="Posible clave expuesta",
                    check_type="secret_leak",
                ),
                Finding(
                    id="f2",
                    reviewer="correctness",
                    severity="critical",
                    file_path="app.py",
                    claim="Clave Anthropic expuesta",
                    check_type="secret_leak",
                ),
                Finding(
                    id="f3",
                    reviewer="tests",
                    severity="medium",
                    file_path="clean.py",
                    claim="Falta clean.py",
                    check_type="file_missing",
                ),
            ]
            unique = consolidate_findings(findings)
            self.assertEqual(len(unique), 2)

            ledger = ReviewLedger(tmp_root / ".rsc" / "review_ledger.json", max_rounds=3)
            report = FindingVerifier().verify_batch(tmp_root, findings, task_key="t1", ledger=ledger)
            self.assertEqual(report.reported_count, 3)
            self.assertEqual(report.unique_count, 2)
            self.assertEqual(len(report.confirmed), 1)
            self.assertEqual(len(report.refuted), 1)
            self.assertTrue(report.blocking)

            for _ in range(2):
                ledger.record_round("t1", [])
            self.assertFalse(ledger.can_run_round("t1"))

    def test_eval_runner_level3_suite_passes(self) -> None:
        suite_path = REPO_ROOT / ".agents" / "evaluations" / "level3_eval.json"
        report = run_eval_suite(REPO_ROOT, suite_path)
        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["score_pct"], 100.0)



    def test_brain_client_v1_contract_dotenv_and_flush(self) -> None:
        import httpx

        calls = []

        def fake_get(url: str, *args, **kwargs):
            calls.append(("GET", url, kwargs.get("params")))
            if url.endswith("/v1/health"):
                return httpx.Response(200, json={"ok": True, "database": "ok", "version": "1.2.3"})
            if url.endswith("/v1/brains/mine/context"):
                return httpx.Response(200, json={"items": [{"title": "Regla 1"}]})
            if url.endswith("/v1/search"):
                return httpx.Response(200, json={"results": [{"id": "ent_1", "title": "Entry 1"}]})
            return httpx.Response(404, json={})

        def fake_post(url: str, *args, **kwargs):
            calls.append(("POST", url, kwargs.get("json")))
            if url.endswith("/v1/brains/mine/sessions"):
                return httpx.Response(201, json={"id": "sess_99"})
            if url.endswith("/v1/brains/mine/entries"):
                return httpx.Response(201, json={"id": "ent_2"})
            if url.endswith("/v1/brains/mine/proposals"):
                return httpx.Response(201, json={"id": "prop_1"})
            if url.endswith("/v1/sessions/sess_99/summary") or url.endswith("/v1/sessions/sess_99/end"):
                return httpx.Response(200, json={"ok": True})
            return httpx.Response(404, json={})

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "01-TOOLS" / "rsc-brain").mkdir(parents=True)
            (tmp_root / "01-TOOLS" / "rsc-brain" / ".env").write_text(
                "RSC_BRAIN_URL=http://localhost:8090\nRSC_BRAIN_API_KEY=tok_test_123456\nRSC_BRAIN_ID=mine\n",
                encoding="utf-8",
            )
            with patch.dict("os.environ", {}, clear=True):
                # Primero sin servidor: encola en buffer local
                offline_client = BrainClient(base_url="http://localhost:59998", buffer_dir=tmp_root / ".rsc", repo_root=tmp_root)
                self.assertEqual(offline_client.api_key, "tok_test_123456")
                self.assertFalse(offline_client.save_journal("auth/rule", "Usar tokens cortos"))

                # Ahora con servidor simulado: flush + sesión + context + search + propose + cierre
                with patch("runtime.brain_client.httpx.get", side_effect=fake_get), patch(
                    "runtime.brain_client.httpx.post", side_effect=fake_post
                ):
                    online_client = BrainClient(buffer_dir=tmp_root / ".rsc", repo_root=tmp_root)
                    flushed = online_client.flush_buffer()
                    self.assertEqual(flushed, {"flushed": 1, "remaining": 0})
                    online_client.session_start("FTD")
                    self.assertEqual(online_client.session_id, "sess_99")
                    self.assertEqual(len(online_client.get_context(topic="auth")), 1)
                    self.assertEqual(len(online_client.search("Entry")), 1)
                    prop = online_client.propose_wiki_update("arch/auth", "Auth", "Contenido")
                    self.assertEqual(prop["id"], "prop_1")
                    self.assertTrue(online_client.save_session_summary("Hecho", "FTD"))
                    self.assertTrue(online_client.session_end())

            post_urls = [c[1] for c in calls if c[0] == "POST"]
            self.assertIn("http://localhost:8090/v1/brains/mine/sessions", post_urls)
            self.assertIn("http://localhost:8090/v1/brains/mine/entries", post_urls)
            self.assertIn("http://localhost:8090/v1/brains/mine/proposals", post_urls)
            self.assertIn("http://localhost:8090/v1/sessions/sess_99/summary", post_urls)
            self.assertIn("http://localhost:8090/v1/sessions/sess_99/end", post_urls)

    def test_claude_native_hook_blocks_env_write(self) -> None:
        hook_script = REPO_ROOT / ".claude" / "rsc_hook.ts"
        self.assertTrue(hook_script.exists())
        blocked = subprocess.run(
            ["node", "--experimental-strip-types", str(hook_script)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": ".env", "content": "X=1"}}),
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("meta-harness hook", blocked.stderr)

        allowed = subprocess.run(
            ["node", "--experimental-strip-types", str(hook_script)],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": "README.md", "content": "hola"}}),
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(allowed.returncode, 0)


    def test_brain_client_hardening_env_url_and_auth_error(self) -> None:
        import os
        import httpx

        with self.assertRaises(ValueError):
            validate_brain_url("http://remote.example.com:8090")
        self.assertEqual(validate_brain_url("http://localhost:8090/"), "http://localhost:8090")
        self.assertEqual(validate_brain_url("https://brain.example.com/"), "https://brain.example.com")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            env_dir = tmp_root / "01-TOOLS" / "rsc-brain"
            env_dir.mkdir(parents=True)
            (env_dir / ".env").write_text("UNSAFE_VAR=123\nRSC_BRAIN_ID=custom_slug\n", encoding="utf-8")
            with patch.dict("os.environ", {}, clear=True):
                loaded = load_dotenv_files(tmp_root)
                self.assertNotIn("UNSAFE_VAR", os.environ)
                self.assertEqual(loaded.get("RSC_BRAIN_ID"), "custom_slug")

        def fake_post_401(url: str, *args, **kwargs):
            return httpx.Response(401, json={"error": "unauthorized"})

        with patch("runtime.brain_client.httpx.post", side_effect=fake_post_401):
            client = BrainClient(base_url="http://localhost:8090", brain_id="mine")
            res = client.session_start("Answer")
            self.assertEqual(res["status"], "auth_error")
            self.assertIsNotNone(client.auth_error)

        ctx = load_system_context(REPO_ROOT, lane="ASDD")
        self.assertIn("Carril Activo: ASDD", ctx)


if __name__ == "__main__":
    unittest.main()
