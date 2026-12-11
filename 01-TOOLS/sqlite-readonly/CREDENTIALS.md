# Credenciales y Alcance: sqlite-readonly

- **Tipo:** Base de datos local SQLite en modo estrictamente solo lectura (`?mode=ro`).
- **Permisos requeridos:** Lectura sobre el archivo indicado en `SQLITE_DB_PATH`.
- **Restricción:** Cualquier operación `INSERT`, `UPDATE`, `DELETE` o `DROP` debe fallar de forma determinista.
