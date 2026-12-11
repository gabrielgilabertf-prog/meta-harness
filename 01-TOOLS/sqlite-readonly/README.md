# Herramienta: sqlite-readonly

Permite consultar tablas de métricas o auditoría en SQLite sin riesgo de mutación.
Antes de exponer esta herramienta al modelo, `runtime/tool_registry.py` ejecuta `test_connection.py`
para demostrar lectura válida y fallo explícito ante escritura.
