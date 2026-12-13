# AGENTS.md — Mapa Operativo del Meta-Harness

Este archivo es la fuente de verdad operativa del repositorio para cualquier agente o asistente de IA (independiente del modelo).

## 1. Arranque y Contexto (*Start here*)
- Antes de modificar fronteras del sistema o tomar decisiones de arquitectura, consulta `02-DOCS/wiki/index.md` y la memoria compartida en `rsc-brain` (`mem_context` / `mem_search`).
- Lee la regla más cercana en `.agents/rules/` antes de editar archivos en `runtime/` o `control/`.
- Preserva siempre los cambios del usuario que no estén relacionados con la tarea actual.
- Nunca expongas secretos, claves API ni contenidos de `.env`.
- Lee y escribe únicamente en el cerebro configurado en `01-TOOLS/rsc-brain/.env` de este repositorio (`RSC_BRAIN_ID`). No accedas a ningún otro. Antes de usar las herramientas MCP de `rsc-brain`, comprueba que apuntan a ese cerebro; si no, usa la API HTTP con las credenciales de ese `.env` (`runtime/brain_client.py`), sin mostrar la clave.
## 2. Carriles de Trabajo (*Trade*)
Declara explícitamente el carril al inicio de cada turno:
- **Answer**: Solo lectura. Prohibido escribir archivos o crear artefactos.
- **FTD (*Fast-Track Development*)**: Para cambios habituales y acotados. Requiere intención, alcance y *checklist* verificado con evidencia observada.
- **ASDD (*Agent Spec-Driven Development*)**: Para cambios complejos o transversales (autenticación, facturación, CI, migraciones). Detén la implementación hasta obtener aprobación humana de la especificación.

## 3. Verificación (*Verification*)
- Reproduce los fallos antes de corregirlos.
- Ejecuta primero el test más pequeño pertinente y el sensor determinista (`python3 -m runtime.sensors`).
- Informa siempre el comando exacto y el resultado observado; nunca reclames éxito sin evidencia.

## 4. Límites de Aprobación (*Approval boundaries*)
- Prohibido hacer *commit* directo sobre `main` si está bloqueada.
- Solicita confirmación humana antes de ejecutar comandos destructivos o modificar autenticación, facturación, CI o migraciones de base de datos.
- Nunca debilites una comprobación de seguridad ni un test para forzar que pase una validación.
