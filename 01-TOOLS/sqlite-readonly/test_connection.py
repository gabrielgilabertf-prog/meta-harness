"""Verificación determinista de solo lectura para sqlite-readonly."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "verify.db"
        # Crear DB temporal con una tabla de prueba
        rw_conn = sqlite3.connect(db_path)
        rw_conn.execute("CREATE TABLE health (ok INTEGER)")
        rw_conn.execute("INSERT INTO health VALUES (1)")
        rw_conn.commit()
        rw_conn.close()

        # Abrir en modo estricto solo lectura (?mode=ro)
        ro_uri = f"file:{db_path}?mode=ro"
        ro_conn = sqlite3.connect(ro_uri, uri=True)
        try:
            row = ro_conn.execute("SELECT ok FROM health").fetchone()
            if not row or row[0] != 1:
                print("[FAIL] Lectura fallida en modo solo lectura")
                return 1

            # Verificar que la escritura falla determinísticamente
            try:
                ro_conn.execute("INSERT INTO health VALUES (2)")
                print("[FAIL] Se permitió escritura en herramienta declarada como solo lectura")
                return 1
            except sqlite3.OperationalError:
                print("[OK] sqlite-readonly: lectura verificada y escritura bloqueada")
                return 0
        finally:
            ro_conn.close()


if __name__ == "__main__":
    sys.exit(main())
