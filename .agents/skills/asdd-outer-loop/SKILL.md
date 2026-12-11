---
name: asdd-outer-loop
description: Flujo de Nivel 3 para tareas complejas (ASDD Spec, rsc risk y finding-verifier).
---

# Skill: ASDD y Outer Loop (Nivel 3)

1. **Especificación ASDD (4 preguntas):** Antes de aprobar o ejecutar cambios en `auth`, `billing`, `ci` o `migrations`, genera la especificación en `.rsc/specs/<approval_id>.json` cubriendo capacidad de usuario, resultado esperado, invariantes y comando de prueba.
2. **Evaluación de riesgo (`rsc risk`):**
   - **Tier 0:** Solo lectura o documentación (`.md`), sin revisores.
   - **Tier 1:** Código ordinario, requiere `fresh-context-reviewer`.
   - **Tier 2:** Áreas críticas o *diffs* extensos, requiere 3 revisores adversariales (`correctness`, `security`, `tests`) y `finding-verifier`.
3. **Verificador escéptico (`finding-verifier`):** Parte de que todo hallazgo es falso hasta reproducirlo o trazarlo con evidencia determinista; el *Review Ledger* limita el ciclo a un máximo de 3 rondas sin repetir hallazgos.
