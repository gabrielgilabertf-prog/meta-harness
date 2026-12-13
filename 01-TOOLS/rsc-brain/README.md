# Herramienta: `rsc-brain` (Memoria compartida vía HTTP)

Conexión obligatoria para usar el harness (configúrala según `CREDENTIALS.md`). Conecta el Meta-Harness con el servidor autohospedado de `rsc-brain` para:
- Recuperar contexto de sesión (`mem_context`, `mem_search`).
- Guardar aprendizajes y decisiones en el *Journal* (`mem_save`).
- Enviar propuestas de compilación hacia la *Wiki* (`brain_propose`).
- Cerrar la sesión con un resumen (`mem_session_summary`).

Antes de exponer esta herramienta al modelo en producción, ejecuta `python3 01-TOOLS/rsc-brain/test_connection.py`.
