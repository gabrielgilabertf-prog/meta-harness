# Regla de Ruta: `runtime/` (Python 3.12+)

- Toda llamada a la API de Anthropic debe pasar por `runtime/anthropic_client.py` y reportar tokens al controlador de presupuesto (`runtime/budget.py`).
- Ninguna herramienta de escritura puede ejecutarse sin pasar antes por el verificador de *hooks* de `control/`.
- Después de modificar archivos `.py`, ejecuta `python3 -m runtime.sensors` antes de dar por cerrada la tarea.
