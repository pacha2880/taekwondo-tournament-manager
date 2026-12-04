---
name: fabrica
description: Cómo orquestar la implementación de una versión del backlog con agentes — esqueleto en serie, carriles en paralelo por archivos disjuntos, un PR por bloque a dev y merge de a uno. Usar cuando se implementa una versión entera o varios bloques sin el usuario presente.
---

# Fábrica: una versión del backlog, de spec a `dev`

El orquestador es la conversación principal: decide, reparte, revisa y mergea. No escribe el código de los carriles.
El porqué está en `docs/DECISIONS.md` (2026-12-04).

## Fases de una versión

1. **Spec.** Cada bloque de `docs/BACKLOG.md` necesita su tabla de casos (entrada → resultado esperado). Si falta, el
   orquestador la escribe. Una ambigüedad de negocio se le pregunta al usuario, todas juntas en una tanda de
   preguntas con opciones; un detalle técnico con una opción obvia lo decide el orquestador y lo anota en
   `DECISIONS.md`.
2. **Esqueleto (en serie, un PR).** Todo lo que los carriles comparten: modelos, la única migración de la versión,
   schemas y servicios vacíos que fallan rápido. Así los carriles no se pisan en `app/models.py`, `app/schemas.py`
   ni `alembic/`. Si la versión es chica, no hace falta: va directo como un carril.
3. **Carriles (en paralelo).** Un carril es un bloque con su lista cerrada de archivos. Dos carriles en paralelo no
   comparten archivos de `app/`; los `.md` compartidos (`CHANGELOG.md`, `docs/API.md`) se resuelven al rebasar. No más
   de 3 carriles a la vez: más no ganan tiempo y cuestan rebases.
4. **Merge de a uno.** Cada PR con el CI en verde se mergea a `dev`; las ramas abiertas se rebasan sobre el `dev` nuevo
   y vuelven a correr la suite antes de su merge.
5. **Cierre.** Simulador con muchas semillas, docs al día y `/release` (lo libera el usuario: tag y PR a `main`).

## Cadena de cada PR (la hace un agente obrero)

1. Rama `<versión>/<bloque>` desde `origin/dev`, en su propio worktree.
2. Tests de la tabla en rojo, commit `test:`.
3. Implementación hasta la suite completa en verde.
4. Pruebas al azar: el simulador y el oráculo (`tests/simulation/`) aprenden las acciones e invariantes nuevos del
   bloque (regla `.claude/rules/tests-aleatorios.md`).
5. Docs con la skill `documentar-cambio`. Commit `feat:`/`fix:` con la skill `commit`.
6. Push de la rama y `gh pr create --base dev`.

El orquestador después: corre el agente `revisor` sobre el PR, manda los arreglos al obrero (máx. 3 vueltas), espera el
CI (`gh pr checks <n> --watch`) y mergea con `gh pr merge <n> --merge --delete-branch`. Tras el merge, si cambió la
API, el aviso a Kike en Notion (skill `commit`, paso 7).

## Encargo de un obrero

El obrero es un agente `general-purpose` con `isolation: worktree`. Su encargo lleva siempre:

- la ruta del worktree en WSL y el nombre de la rama;
- el bloque y su tabla de casos (copiados, no «ver el backlog»);
- la lista de archivos que puede tocar y los que no (`app/models.py`, `app/schemas.py`, `alembic/` solo en el
  esqueleto);
- los comandos de la sección siguiente;
- «leé `CLAUDE.md`, las reglas de `.claude/rules/` que apliquen y la skill `ponytail`»;
- respuesta: número de PR, `N passed`, y dudas o desvíos en 5 líneas como máximo.

## Comandos

- Git, desde Windows sobre la ruta UNC: `git -c safe.directory=* -C <ruta> ...`.
- Tests: `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -- bash -lc 'cd <ruta wsl> && ../../../.venv/bin/pytest -q'`.
  Cada suite usa SQLite en memoria: varias a la vez no se pisan.
- `gh` corre en WSL desde el checkout principal (dentro de un worktree falla porque `.git` apunta a una ruta de
  Windows): `MSYS_NO_PATHCONV=1 wsl.exe -d Ubuntu-22.04 -- bash -lc 'cd ~/proyectos/taekwondo-torneos &&
  ~/.local/bin/gh pr create --base dev --head <rama> ...'`.

## Cuándo parar

- Una regla de negocio que no está en la tabla ni se deduce del backlog: el carril para y se pregunta al usuario; los
  otros carriles siguen.
- Un cambio incompatible de la API: se pregunta antes del merge (`dev` es compartido con el frontend de Kike).
- Cuentas o claves reales de servicios externos (Firebase, Brevo): el código las lee del entorno y funciona sin ellas
  con un doble; cargarlas en Render es del usuario.
