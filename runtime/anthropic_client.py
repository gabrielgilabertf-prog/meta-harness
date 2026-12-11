"""Adaptador de Anthropic Messages API y Claude Code CLI (con modo --mock)."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import re
import shutil
import subprocess
from typing import Any
import uuid
import httpx


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class ModelResponse:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    stop_reason: str = "end_turn"

    @property
    def is_final_answer(self) -> bool:
        return len(self.tool_calls) == 0


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Extrae un objeto JSON desde texto plano o bloques ```json ... ```."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    elif not cleaned.startswith("{"):
        brace_match = re.search(r"(\{.*\})", cleaned, flags=re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


class AnthropicAdapter:
    """Cliente unificado para Anthropic Messages API, Claude Code CLI y modo --mock."""

    def __init__(
        self,
        model: str = "claude-sonnet-4-20250514",
        max_tokens: int = 4096,
        temperature: float = 0.0,
        mock: bool = False,
        backend: str = "auto",
    ) -> None:
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.mock = mock
        self.api_key = os.getenv("ANTHROPIC_API_KEY", "")
        self.claude_bin = shutil.which("claude")
        self.resolved_backend = self._resolve_backend(backend, mock)
        self._mock_turn = 0

    def _resolve_backend(self, backend: str, mock: bool) -> str:
        if mock or backend == "mock":
            return "mock"
        if backend in ("api", "claude-cli"):
            return backend
        if self.api_key:
            return "api"
        if self.claude_bin:
            return "claude-cli"
        return "unconfigured"

    def chat(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        if self.resolved_backend == "mock":
            return self._mock_chat(messages)
        if self.resolved_backend == "claude-cli":
            return self._claude_cli_chat(system_prompt, messages, tools)
        if self.resolved_backend == "api":
            return self._api_chat(system_prompt, messages, tools)

        raise RuntimeError(
            "No hay backend configurado: define ANTHROPIC_API_KEY, instala/autentica 'claude' CLI "
            "o ejecuta con --mock."
        )

    def _api_chat(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        if not self.api_key:
            raise RuntimeError(
                "Falta ANTHROPIC_API_KEY en el entorno. Usa --backend claude-cli o --mock."
            )

        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "system": system_prompt,
            "messages": messages,
        }
        if tools:
            payload["tools"] = tools

        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=payload,
            timeout=60.0,
        )
        resp.raise_for_status()
        data = resp.json()

        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in data.get("content", []):
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block["id"],
                        name=block["name"],
                        input=block.get("input", {}),
                    )
                )

        usage = data.get("usage", {})
        return ModelResponse(
            content="\n".join(text_parts).strip(),
            tool_calls=tool_calls,
            input_tokens=int(usage.get("input_tokens", 0)),
            output_tokens=int(usage.get("output_tokens", 0)),
            stop_reason=str(data.get("stop_reason", "end_turn")),
        )

    def _claude_cli_chat(
        self,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> ModelResponse:
        claude_exe = self.claude_bin or shutil.which("claude")
        if not claude_exe:
            raise RuntimeError(
                "No se encontró el binario 'claude' en el PATH. Instala Claude Code CLI o usa --mock."
            )

        cli_system = (
            f"{system_prompt}\n\n"
            "## Protocolo estricto de salida (Meta-Harness Runtime)\n"
            "No ejecutes herramientas por tu cuenta; el runtime Python ejecuta todas las herramientas "
            "tras validarlas con control/cli.ts y sensors.py.\n"
            "Responde ÚNICAMENTE con un objeto JSON válido con esta estructura exacta:\n"
            '{"thought": "explicación breve", "tool_calls": [{"name": "nombre", "input": {...}}], "final_answer": null}\n'
            "- Si necesitas llamar herramientas, ponlas en 'tool_calls' y deja 'final_answer' en null.\n"
            "- Si ya tienes la respuesta definitiva, deja 'tool_calls': [] y pon el texto en 'final_answer'.\n"
            f"\nHerramientas disponibles:\n{json.dumps(tools, ensure_ascii=False, indent=2)}"
        )

        conversation_dump = json.dumps(messages, ensure_ascii=False, indent=2)
        user_prompt = (
            "Historial de conversación y resultados de herramientas hasta este turno:\n"
            f"{conversation_dump}\n\n"
            "Devuelve ahora el siguiente paso en JSON válido."
        )

        cmd = [
            claude_exe,
            "-p",
            user_prompt,
            "--output-format",
            "json",
            "--system-prompt",
            cli_system,
            "--tools",
            "",
        ]
        if self.model:
            cmd.extend(["--model", self.model])

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(f"Error ejecutando claude CLI (exit {proc.returncode}): {err}")

        raw_stdout = proc.stdout.strip()
        input_tokens = 0
        output_tokens = 0
        model_text = raw_stdout

        try:
            cli_envelope = json.loads(raw_stdout)
            if isinstance(cli_envelope, dict):
                usage = cli_envelope.get("usage", {})
                if isinstance(usage, dict):
                    input_tokens = int(usage.get("input_tokens", 0))
                    output_tokens = int(usage.get("output_tokens", 0))
                if "result" in cli_envelope and isinstance(cli_envelope["result"], str):
                    model_text = cli_envelope["result"]
        except json.JSONDecodeError:
            pass

        parsed = _extract_json_object(model_text)
        if parsed is None:
            return ModelResponse(
                content=model_text,
                tool_calls=[],
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                stop_reason="end_turn",
            )

        raw_calls = parsed.get("tool_calls") or []
        tool_calls: list[ToolCall] = []
        for idx, item in enumerate(raw_calls):
            if isinstance(item, dict) and "name" in item:
                tool_calls.append(
                    ToolCall(
                        id=str(item.get("id") or f"cli_tool_{idx}_{uuid.uuid4().hex[:6]}"),
                        name=str(item["name"]),
                        input=item.get("input") if isinstance(item.get("input"), dict) else {},
                    )
                )

        if tool_calls:
            return ModelResponse(
                content=str(parsed.get("thought") or ""),
                tool_calls=tool_calls,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                stop_reason="tool_use",
            )

        final_text = parsed.get("final_answer") or parsed.get("thought") or model_text
        return ModelResponse(
            content=str(final_text),
            tool_calls=[],
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            stop_reason="end_turn",
        )

    def _mock_chat(self, messages: list[dict[str, Any]]) -> ModelResponse:
        self._mock_turn += 1
        if self._mock_turn == 1:
            return ModelResponse(
                content="Voy a leer AGENTS.md para verificar las reglas del repositorio.",
                tool_calls=[
                    ToolCall(
                        id="mock_tool_1",
                        name="read_file",
                        input={"path": "AGENTS.md"},
                    )
                ],
                input_tokens=250,
                output_tokens=60,
                stop_reason="tool_use",
            )
        return ModelResponse(
            content=(
                "Simulación completada: he leído AGENTS.md, verificado las guardas del carril "
                "y ejecutado los sensores deterministas sin errores."
            ),
            tool_calls=[],
            input_tokens=320,
            output_tokens=80,
            stop_reason="end_turn",
        )
