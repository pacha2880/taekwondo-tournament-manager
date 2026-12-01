---
name: implementar-bloque
description: Ciclo fijo para implementar un bloque del backlog — tests de su tabla de casos primero, implementación, documentación, commit, revisión y push. Usar cuando el usuario pide implementar un bloque o una versión ya especificada en docs/BACKLOG.md.
---

# Implementar un bloque

Un bloque por vez, en el orden del spec de la versión en `docs/BACKLOG.md`, en la rama `dev`.

1. **Leer** el bloque y su tabla de casos en `docs/BACKLOG.md`.
2. **Tests de la tabla primero** (agente `implement`): un test por fila; tienen que fallar. Commit aparte
   `test: ...`. Si el bloque no tiene tabla (cambio sin regla de negocio), saltar este paso.
3. **Implementar** (agente `implement`) hasta que la suite completa esté en verde (`.venv/bin/pytest -q`).
4. **Documentar**: seguir la skill `documentar-cambio`.
5. **Commit** `feat:` o `fix:` según la skill `commit`.
6. **Revisar** con el agente `revisor` y arreglar lo que encuentre, como dice la skill `commit`.
7. **Push** a `dev` y aviso al frontend en Notion, como dice la skill `commit` (con `/release` si era el último
   bloque de la versión).

Si en cualquier paso aparece una regla que no está en la tabla, parar y preguntar al usuario: no decidirla solo.
