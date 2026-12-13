# Credenciales para `rsc-brain` (obligatorio)

Para usar el Meta-Harness es necesario conectarlo a un `rsc-brain` (solo `--mock` funciona sin él):

1. Ten en marcha un servidor `rsc-brain` (local o remoto; las URL remotas exigen HTTPS).
2. Genera un token personal y anota el slug del brain que quieras usar.
3. Copia la plantilla (nunca hagas commit de `.env`):
   `cp 01-TOOLS/rsc-brain/.env.example 01-TOOLS/rsc-brain/.env`
4. Rellena `RSC_BRAIN_URL`, `RSC_BRAIN_API_KEY` y `RSC_BRAIN_ID`. Con alguna vacía, el harness no arranca y muestra estas instrucciones. Ejemplo:

```bash
RSC_BRAIN_URL=http://localhost:8090
RSC_BRAIN_API_KEY=<tu token personal>
RSC_BRAIN_ID=<slug de tu brain>
```

5. Comprueba la conexión: `.venv/bin/python3 01-TOOLS/rsc-brain/test_connection.py`
