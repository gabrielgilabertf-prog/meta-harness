---
name: ftd-workflow
description: Flujo Fast-Track Development (FTD) para cambios habituales y acotados con verificación observada.
---

# Skill: Fast-Track Development (FTD)

1. Resume en 2 líneas la intención y los archivos afectados.
2. Verifica que el cambio no toque áreas de alto impacto (`auth`, `billing`, `ci`, `migrations`). Si las toca, escala a **ASDD**.
3. Ejecuta el cambio y corre los sensores deterministas (`python3 -m runtime.sensors` y tests unitarios).
4. Marca el checklist únicamente con la salida real observada.
