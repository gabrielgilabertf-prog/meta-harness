"""Contrato determinista de conexión para rsc-brain (01-TOOLS/rsc-brain, API /v1)."""

from __future__ import annotations

import os
from pathlib import Path
import sys
from urllib.parse import urlparse
import httpx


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
        response = httpx.get(f"{base_url}/v1/health", headers=headers, timeout=5.0)
        if response.status_code != 200:
            print(f"[FAIL] rsc-brain devolvió HTTP {response.status_code} en {base_url}/v1/health")
            return 1

        data = response.json()
        if not data.get("ok"):
            print(f"[FAIL] rsc-brain reporta estado no saludable: {data}")
            return 1

        if not api_key:
            print(f"[OK] rsc-brain accesible en {base_url} (sin RSC_BRAIN_API_KEY; configura .env para autenticar)")
            return 0

        version = data.get("version")
        if not version:
            print(f"[FAIL] Token RSC_BRAIN_API_KEY rechazado por {base_url}/v1/health (sin versión en respuesta)")
            return 1

        ctx_resp = httpx.get(
            f"{base_url}/v1/brains/{brain_id}/context",
            headers=headers,
            timeout=5.0,
        )
        if ctx_resp.status_code != 200:
            print(
                f"[FAIL] Token válido (v{version}), pero GET /v1/brains/{brain_id}/context devolvió HTTP {ctx_resp.status_code}"
            )
            return 1

        print(f"[OK] rsc-brain v{version} autenticado en {base_url} (brain='{brain_id}')")
        return 0
    except (httpx.HTTPError, ValueError) as exc:
        print(f"[FAIL] No se pudo conectar a rsc-brain en {base_url}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
