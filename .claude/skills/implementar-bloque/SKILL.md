---
name: implementar-bloque
description: Ciclo fijo para implementar un bloque del backlog — tests de su tabla de casos primero, implementación, documentación, commit, revisión y push. Usar cuando el usuario pide implementar un bloque o una versión ya especificada en docs/BACKLOG.md.
---

# Implementar un bloque

Un bloque en su propia rama desde `origin/dev` (skill `commit`). Para una versión entera con varios bloques, la skill
`fabrica` dice qué va en serie y qué en paralelo.

1. **Leer** el bloque y su tabla de casos en `docs/BACKLOG.md`.
2. **Tests de la tabla primero** (agente `implement`): un test por fila; tienen que fallar. Commit aparte
   `test: ...`. Si el bloque no tiene tabla (cambio sin regla de negocio), saltar este paso.
3. **Implementar** (agente `implement`) hasta que la suite completa esté en verde (`.venv/bin/pytest -q`).
4. **Pruebas al azar**: sumar al simulador las acciones e invariantes del bloque (`.claude/rules/tests-aleatorios.md`).
5. **Documentar**: seguir la skill `documentar-cambio`.
6. **Commit** `feat:` o `fix:` según la skill `commit`.
7. **PR a `dev`**, revisión con el agente `revisor`, CI en verde, merge y aviso al frontend en Notion, como dice la
   skill `commit` (con `/release` si era el último bloque de la versión).

Si en cualquier paso aparece una regla de negocio que no está en la tabla, parar y preguntar al usuario: no decidirla
solo. Un detalle técnico con una opción obvia se decide y se anota en `docs/DECISIONS.md`.
