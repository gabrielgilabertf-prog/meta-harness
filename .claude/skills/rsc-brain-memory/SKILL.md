---
name: rsc-brain-memory
description: >-
  Flujo de memoria compartida con rsc-brain vía MCP: consultar contexto al iniciar,
  buscar decisiones previas antes de implementar y guardar aprendizajes o propuestas
  de wiki al cerrar sin exponer secretos.
---

# Skill: Memoria Persistente con rsc-brain

1. **Al iniciar sesión o tarea**:
   - Llama a `mem_context` y `mem_session_start` (si está disponible el servidor MCP `rsc-brain`).
   - Busca decisiones previas con `mem_search` antes de proponer cambios de arquitectura.
2. **Durante el trabajo**:
   - Guarda decisiones concretas ("qué se decidió y por qué", "qué se probó y falló") usando `mem_save` con un `topic` claro (ej. `architecture/auth`, `ops/deploy`).
3. **Wiki del proyecto**:
   - Para actualizar documentación consolidada, usa `brain_propose` (queda pendiente de revisión humana en *Review later*).
4. **Regla de seguridad**:
   - Nunca guardes contraseñas, tokens, claves API ni fragmentos de `.env` en `rsc-brain`.
5. **Al cerrar sesión**:
   - Resume lo construido y verificado con `mem_session_summary` y `mem_session_end`.
