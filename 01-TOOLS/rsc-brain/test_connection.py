"""Contrato determinista de conexión para rsc-brain (01-TOOLS/rsc-brain, API /v1)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


ALLOWED_ENV_KEYS = frozenset({"RSC_BRAIN_URL", "RSC_BRAIN_API_KEY", "RSC_BRAIN_ID"})
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _load_dotenv(repo_root: Path) -> None:
    for env_path in (repo_root / "01-TOOLS" / "rsc-brain" / ".env", repo_root / ".env"):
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


def _http_get_json(url: str, headers: dict[str, str], timeout: float = 5.0) -> tuple[int, dict]:
    req = Request(url, headers=headers, method="GET")
    with urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        body = resp.read().decode("utf-8")
        return status, json.loads(body)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent.parent
    _load_dotenv(repo_root)

    base_url = os.getenv("RSC_BRAIN_URL", "http://localhost:8090").strip().rstrip("/")
    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        print(f"[FAIL] RSC_BRAIN_URL inválida: '{base_url}'")
        return 1
    if parsed.scheme == "http" and host not in LOCAL_HOSTS:
        print(f"[FAIL] RSC_BRAIN_URL remota debe usar HTTPS para proteger el token: '{base_url}'")
        return 1

    api_key = os.getenv("RSC_BRAIN_API_KEY", "")
    brain_id = os.getenv("RSC_BRAIN_ID", "mine")
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    try:
        status, data = _http_get_json(f"{base_url}/v1/health", headers=headers)
        if status != 200 or not data.get("ok"):
            print(f"[FAIL] rsc-brain reporta estado no saludable ({status}): {data}")
            return 1

        if not api_key:
            print(f"[OK] rsc-brain accesible en {base_url} (sin RSC_BRAIN_API_KEY; configura .env para autenticar)")
            return 0

        version = data.get("version")
        if not version:
            print(f"[FAIL] Token RSC_BRAIN_API_KEY rechazado por {base_url}/v1/health (sin versión en respuesta)")
            return 1

        ctx_status, _ = _http_get_json(f"{base_url}/v1/brains/{brain_id}/context", headers=headers)
        if ctx_status != 200:
            print(f"[FAIL] Token válido (v{version}), pero GET /v1/brains/{brain_id}/context devolvió HTTP {ctx_status}")
            return 1

        print(f"[OK] rsc-brain v{version} autenticado en {base_url} (brain='{brain_id}')")
        return 0
    except HTTPError as exc:
        print(f"[FAIL] rsc-brain devolvió HTTP {exc.code} en {base_url}")
        return 1
    except (URLError, ValueError, OSError) as exc:
        print(f"[FAIL] No se pudo conectar a rsc-brain en {base_url}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
