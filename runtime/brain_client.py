"""Cliente HTTP real hacia rsc-brain API /v1 (Sessions, Context, Search, Entries, Proposals)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse
import httpx


SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}"), "[REDACTED_ANTHROPIC_KEY]"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._-]{12,}"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"(?i)(api_key|password|secret|token)\s*[:=]\s*['\"]?[^\s'\"]{6,}"), r"\1=[REDACTED]"),
)

VALID_LINK_TYPES = ("depends_on", "part_of", "supersedes", "contradicts", "related_to")
VALID_ENTRY_TYPES = ("decision", "learning", "attempt", "fact")
ALLOWED_ENV_KEYS = frozenset({"RSC_BRAIN_URL", "RSC_BRAIN_API_KEY", "RSC_BRAIN_ID"})
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def redact_secrets(text: str) -> str:
    """Elimina secretos antes de almacenar cualquier entrada en rsc-brain o buffer local."""
    cleaned = text
    for pattern, replacement in SECRET_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def validate_brain_url(raw_url: str) -> str:
    """Valida que RSC_BRAIN_URL use HTTPS o HTTP solo sobre localhost."""
    cleaned = raw_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"URL de rsc-brain inválida: '{raw_url}'")
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host not in LOCAL_HOSTS:
        raise ValueError(
            f"RSC_BRAIN_URL remota debe usar HTTPS para proteger el Bearer token (recibido: '{raw_url}')."
        )
    return cleaned


def load_dotenv_files(repo_root: Path | None = None) -> dict[str, str]:
    """Carga únicamente claves permitidas desde .env sin sobrescribir os.environ."""
    loaded: dict[str, str] = {}
    if repo_root is None:
        return loaded

    candidates = [
        repo_root / "01-TOOLS" / "rsc-brain" / ".env",
        repo_root / ".env",
    ]
    for env_path in candidates:
        if not env_path.exists():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if (
                key in ALLOWED_ENV_KEYS
                and key not in os.environ
                and val
                and val != "replace_with_your_token"
            ):
                os.environ[key] = val
                loaded[key] = val
    return loaded


class BrainClient:
    """Conecta el runtime en Python con la API HTTP /v1 de rsc-brain."""

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        brain_id: str | None = None,
        timeout: float = 5.0,
        buffer_dir: Path | None = None,
        repo_root: Path | None = None,
    ) -> None:
        inferred_root = repo_root or (buffer_dir.parent if buffer_dir and buffer_dir.name == ".rsc" else None)
        load_dotenv_files(inferred_root)

        raw_url = base_url or os.getenv("RSC_BRAIN_URL", "")
        self.api_key = api_key if api_key is not None else os.getenv("RSC_BRAIN_API_KEY", "")
        self.brain_id = brain_id or os.getenv("RSC_BRAIN_ID", "")
        try:
            self.base_url = validate_brain_url(raw_url) if raw_url else ""
        except ValueError:
            # Con la configuración completa el error es real; a medias, queda sin configurar.
            if self.api_key and self.brain_id:
                raise
            self.base_url = ""
        self.timeout = timeout
        self.buffer_dir = buffer_dir
        self.session_id: str | None = None
        self.auth_error: str | None = None

    @property
    def configured(self) -> bool:
        """rsc-brain solo se usa con URL, token y brain definidos."""
        return bool(self.base_url and self.api_key and self.brain_id)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _check_auth_status(self, resp: httpx.Response) -> bool:
        """Registra errores 401/403 para distinguir fallo de token frente a servidor offline."""
        if resp.status_code in (401, 403):
            self.auth_error = f"HTTP {resp.status_code} (token inválido o sin permisos en '{self.brain_id}')"
            return True
        return False

    @staticmethod
    def _safe_json(resp: httpx.Response) -> Any:
        """Parsea JSON de forma segura; devuelve None si la respuesta es HTML, vacía o inválida."""
        try:
            return resp.json()
        except (ValueError, httpx.HTTPError):
            return None

    @staticmethod
    def _extract_items(data: Any) -> list[dict[str, Any]]:
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        if not isinstance(data, dict):
            return []
        for key in ("results", "items", "entries", "pages", "context"):
            val = data.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
        return []

    def _buffer_file(self) -> Path | None:
        if not self.buffer_dir:
            return None
        return self.buffer_dir / "brain_journal_buffer.jsonl"

    def _append_local_buffer(self, event_type: str, payload: dict[str, Any]) -> None:
        buf_file = self._buffer_file()
        if not buf_file:
            return
        buf_file.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": event_type,
            "brain_id": self.brain_id,
            "payload": payload,
        }
        with buf_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def health(self) -> dict[str, Any]:
        """Consulta /v1/health; incluye 'version' cuando el Bearer token es válido."""
        try:
            resp = httpx.get(
                f"{self.base_url}/v1/health",
                headers=self._headers(),
                timeout=self.timeout,
            )
            if self._check_auth_status(resp):
                return {"ok": False, "status_code": resp.status_code, "auth_error": self.auth_error}
            data = self._safe_json(resp)
            if resp.status_code == 200 and isinstance(data, dict):
                return data
            return {"ok": False, "status_code": resp.status_code}
        except httpx.HTTPError as exc:
            return {"ok": False, "error": str(exc)}

    def session_start(self, lane: str) -> dict[str, Any]:
        """Abre sesión en POST /v1/brains/{slug}/sessions."""
        try:
            resp = httpx.post(
                f"{self.base_url}/v1/brains/{self.brain_id}/sessions",
                json={"purpose": f"meta-harness lane={lane}"},
                headers=self._headers(),
                timeout=self.timeout,
            )
            if self._check_auth_status(resp):
                return {"status": "auth_error", "lane": lane, "http_status": resp.status_code}
            if resp.status_code in (200, 201):
                data = self._safe_json(resp)
                if isinstance(data, dict):
                    sid = data.get("id") or data.get("sessionId")
                    if not sid and isinstance(data.get("session"), dict):
                        sid = data["session"].get("id")
                    if isinstance(sid, str) and sid:
                        self.session_id = sid
                    return data
        except httpx.HTTPError:
            pass
        return {"status": "offline_fallback", "lane": lane}

    def get_context(self, topic: str | None = None, max_items: int | None = None) -> list[dict[str, Any]]:
        """Consulta GET /v1/brains/{slug}/context."""
        params: dict[str, Any] = {}
        if topic:
            params["task"] = topic
        if max_items is not None:
            params["max"] = max_items
        try:
            resp = httpx.get(
                f"{self.base_url}/v1/brains/{self.brain_id}/context",
                params=params,
                headers=self._headers(),
                timeout=self.timeout,
            )
            if self._check_auth_status(resp):
                return []
            if resp.status_code == 200:
                data = self._safe_json(resp)
                if data is not None:
                    items = self._extract_items(data)
                    if items:
                        return items
                    if isinstance(data, dict) and data:
                        return [data]
        except httpx.HTTPError:
            return []
        return []

    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Consulta GET /v1/search?q=...&brains=...&limit=..."""
        try:
            resp = httpx.get(
                f"{self.base_url}/v1/search",
                params={"q": query, "brains": self.brain_id, "limit": limit},
                headers=self._headers(),
                timeout=self.timeout,
            )
            if self._check_auth_status(resp):
                return []
            if resp.status_code == 200:
                data = self._safe_json(resp)
                return self._extract_items(data)
        except httpx.HTTPError:
            return []
        return []

    def _post_entry(self, payload: dict[str, Any]) -> bool:
        try:
            resp = httpx.post(
                f"{self.base_url}/v1/brains/{self.brain_id}/entries",
                json=payload,
                headers=self._headers(),
                timeout=self.timeout,
            )
            if self._check_auth_status(resp):
                return False
            if resp.status_code in (200, 201):
                data = self._safe_json(resp)
                return isinstance(data, dict)
        except httpx.HTTPError:
            return False
        return False

    def save_journal(
        self,
        topic: str,
        content: str,
        kind: str = "learning",
        title: str | None = None,
        tags: list[str] | None = None,
    ) -> bool:
        """Guarda una entrada en POST /v1/brains/{slug}/entries (con redacción de secretos)."""
        safe_content = redact_secrets(content)
        entry_type = kind if kind in VALID_ENTRY_TYPES else "learning"
        entry_title = title or f"{topic}: {safe_content.splitlines()[0][:60]}"
        payload: dict[str, Any] = {
            "type": entry_type,
            "title": entry_title,
            "content": safe_content,
            "topic": topic,
        }
        if tags:
            payload["tags"] = tags
        if self.session_id:
            payload["sessionId"] = self.session_id

        if self._post_entry(payload):
            return True

        self._append_local_buffer("journal", payload)
        return False

    def _post_proposal(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        try:
            resp = httpx.post(
                f"{self.base_url}/v1/brains/{self.brain_id}/proposals",
                json=payload,
                headers=self._headers(),
                timeout=self.timeout,
            )
            if self._check_auth_status(resp):
                return None
            if resp.status_code in (200, 201):
                data = self._safe_json(resp)
                if isinstance(data, dict):
                    return data
        except httpx.HTTPError:
            return None
        return None

    def propose_wiki_update(
        self,
        slug: str,
        title: str,
        content: str,
        reason: str = "",
        source_journal_ids: list[str] | None = None,
        links: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Envía una propuesta al wiki vía POST /v1/brains/{slug}/proposals."""
        safe_content = redact_secrets(content)
        validated_links = [
            lnk for lnk in (links or []) if lnk.get("type") in VALID_LINK_TYPES and lnk.get("target")
        ]
        full_reason = redact_secrets(reason) if reason else f"Propuesta generada para {slug}"
        if validated_links:
            links_summary = ", ".join(f"{l['type']}->{l['target']}" for l in validated_links)
            full_reason = f"{full_reason} [links: {links_summary}]"

        payload: dict[str, Any] = {
            "title": title,
            "reason": full_reason,
            "ops": [
                {
                    "op": "write",
                    "address": slug,
                    "content": safe_content,
                }
            ],
            "collected": source_journal_ids or [],
        }

        res = self._post_proposal(payload)
        if res is not None:
            return res

        self._append_local_buffer("proposal", payload)
        status = "auth_error_buffered" if self.auth_error else "buffered_locally"
        return {"status": status, "slug": slug}

    def flush_buffer(self) -> dict[str, int]:
        """Reintenta enviar entradas pendientes del buffer local hacia rsc-brain."""
        buf_file = self._buffer_file()
        if not buf_file or not buf_file.exists():
            return {"flushed": 0, "remaining": 0}

        lines = [ln for ln in buf_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return {"flushed": 0, "remaining": 0}

        flushed = 0
        remaining_lines: list[str] = []
        for ln in lines:
            try:
                record = json.loads(ln)
            except json.JSONDecodeError:
                continue

            ev = record.get("event")
            payload = record.get("payload", {})
            ok = False
            if ev == "journal" and isinstance(payload, dict):
                ok = self._post_entry(payload)
            elif ev == "proposal" and isinstance(payload, dict):
                ok = self._post_proposal(payload) is not None

            if ok:
                flushed += 1
            else:
                remaining_lines.append(ln)

        if remaining_lines:
            buf_file.write_text("\n".join(remaining_lines) + "\n", encoding="utf-8")
        else:
            buf_file.unlink(missing_ok=True)

        return {"flushed": flushed, "remaining": len(remaining_lines)}

    def save_session_summary(self, summary: str, lane: str) -> bool:
        """Guarda el resumen de sesión como entrada y dispara POST /v1/sessions/{id}/summary."""
        saved = self.save_journal(
            topic="session/summary",
            content=f"[{lane}] {redact_secrets(summary)}",
            kind="learning",
            title=f"Resumen de sesión ({lane})",
        )
        if self.session_id:
            try:
                httpx.post(
                    f"{self.base_url}/v1/sessions/{self.session_id}/summary",
                    headers=self._headers(),
                    timeout=self.timeout,
                )
            except httpx.HTTPError:
                pass
        return saved

    def session_end(self, session_id: str | None = None) -> bool:
        """Cierra la sesión activa vía POST /v1/sessions/{id}/end."""
        sid = session_id or self.session_id
        if not sid:
            return False
        try:
            resp = httpx.post(
                f"{self.base_url}/v1/sessions/{sid}/end",
                headers=self._headers(),
                timeout=self.timeout,
            )
            if resp.status_code in (200, 201, 204):
                if sid == self.session_id:
                    self.session_id = None
                return True
        except httpx.HTTPError:
            return False
        return False
