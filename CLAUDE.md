# Contexto para asistentes de IA

Sistema de torneos de taekwondo: solo una API JSON en FastAPI (`/api/v1`); la interfaz es un frontend externo. El porqué de
cada decisión no obvia está en `docs/DECISIONS.md`, el roadmap en `docs/BACKLOG.md`, la guía para quien
consume la API en `docs/API.md`, y la instalación y el versionado en `README.md`. Las reglas de cada área
están en `.claude/rules/` y se cargan solas al tocar esos archivos. Críticas a reglas y riesgos pendientes de
decidir (revisión del 2026-12-16): `docs/REVISION.md`; leerlo antes de la 0.14.0.

## Mapa del código

El código no tiene comentarios ni docstrings: para ubicarse, leer los nombres (`grep -n '^def \|^class ' app/**/*.py`)
y este mapa.

- `app/api/`: un router por recurso. Solo HTTP: valida, bloquea el torneo, llama al servicio y traduce errores a
  códigos. Ayudas comunes en `_common.py`; reglas de estado del torneo en `lifecycle.py`.
- `app/services/`: las reglas de negocio (varias lanzan `HTTPException` directo; `accounts.py` también define
  dependencias). Las tablas de casos que implementan están en `docs/BACKLOG.md`.
- `app/models.py` (tablas y enums), `app/schemas.py` (entrada y salida de la API, y textos de `/docs`),
  `app/api_docs.py` (portada de `/docs`), `alembic/` (migraciones).
- `tests/`: uno por área, `test_api_*` contra la API con SQLite en memoria; el nombre del test (`..._caso_N`) apunta a la
  fila de la tabla de casos del BACKLOG. Fixtures compartidos en `conftest.py`; escenarios armados en `*_scene.py` y
  `schedule_fixtures.py`. `tests/simulation` (simulador con semillas) y `tests/chaos` (Hypothesis, solo Postgres)
  tienen sus reglas en `.claude/rules/tests-aleatorios.md`.
- `scripts/`: datos de demo (`seed_demo_api.py`), borrar todo (`reset_data.py`) y carga del stream en vivo.
- Sin comentarios ni docstrings en `app/`, `tests/`, `alembic/` ni `scripts/` (decisión del 2026-12-16): lo que dirían
  va en nombres, constantes y funciones con nombre, y en el nombre del test; el porqué que no cabe en código, en
  `docs/DECISIONS.md`. Solo quedan las directivas (`# noqa`) y `__doc__ = "..."` en enums y modelos que describen
  `/docs` (es contrato).

## Verificación de cada cambio

`.venv/bin/pytest -q` contra SQLite, siempre y con toda la suite. Nada más en el día a día. Al terminar un sub-paso, seguir el skill `documentar-cambio`.
Cada bloque del backlog se implementa con la skill `implementar-bloque`.
Cada pedido de cambio del usuario se dimensiona primero (S, M o L) con la skill `dimensionar`.

- Postgres y las migraciones (`alembic check`, una sola cabeza) los corre el CI en cada PR, a `dev` y a `main` (job
  `pytest-postgres`). En local solo como respaldo de `/release`.
- **Si se corre Postgres en local, siempre contra la base `taekwondo_test`, nunca `taekwondo`**: la suite
  hace `drop_all` y ya borró una vez los datos de desarrollo (lo bloquea `.claude/hooks/bloquear-pytest-base-dev.sh`).
- Las migraciones las valida el servicio `dev` de Render, que las corre contra Neon en cada push a `dev`.

## Contexto que no está en el repo

- Producción: https://taekwondo-tournament-manager.onrender.com (Render + Neon, Ohio), despliega desde
  `main`. El servicio `dev` de Render despliega la rama `dev` contra una rama `dev` de Neon.
- Producción quedó vacía el 2026-11-26; `dev` tiene los datos de prueba de `scripts/seed_demo_api.py`. Para borrar
  todo (y recargar): `scripts/reset_data.py {local,dev,prod} [--seed]`, con las URLs y el admin en `.env`.
- Un amigo del usuario construye un frontend separado (otra tecnología) contra esta API: la API es un
  producto, con su propia autenticación, CORS y documentación. Un cambio de contrato va al CHANGELOG y a
  `docs/API.md`.

## Reusar, no duplicar

- Nombres de atletas de una llave o combate, y si cada lado está descalificado: `fill_athlete_details` (`app/services/brackets.py`).
- Una llave de exhibición tiene `category_id` nulo: usar `bracket.tournament_id`/`bracket.tournament` y `bracket.rounds_to_win`, nunca `bracket.category.tournament`.
- Regla de encaje de un atleta en una categoría (género, peso, edad, grado): `category_mismatch` (`app/services/eligibility.py`).
- Medallas de cada categoría de combate que no es Festival (`category`, `medals` con los ids de oro, plata y bronce, y `without_fight`): `category_medals` (`app/services/results.py`); `list_podiums` y `club_ranking` parten de ahí.
- Reglas de estado del torneo: `app/api/lifecycle.py`. El estado cambia solo con las acciones `POST .../open-registration`,
  `.../close-registration`, `.../start` y `.../finish`, nunca con `PATCH`. `weigh_in` no se guarda: lo calcula
  `current_status` (`app/models.py`) al vencer la fecha límite; leer `tournament.status` ya lo aplica, escribir va a
  `stored_status`. En los tests, la hora se controla con el fixture `clock`.
- Escritura que revisa el estado del torneo antes de cambiar algo: `lock_tournament_or_404` (`app/services/tournament_access.py`), que bloquea la fila hasta el commit; sin eso, dos requests a la vez pasan los dos la revisión.
- Formato de CI: solo `CI_REGEX` de `app/schemas.py`.
- En los routers, `app/api/_common.py`: `get_or_404`, `lock_and_reread_or_404` (bloquea el torneo y relee la fila),
  `commit_and_refresh`, `reject_emptied` (422 de `PATCH` a `null`) y `errors_as_http` (excepción del servicio → código).
- Hora UTC sin zona, como se guardan las columnas `DateTime`: `clock.utc_now_naive()`.

## Idioma

- Texto visible para el usuario en español: errores de la API (`detail` está pensado para que el frontend lo
  muestre tal cual) y documentación de `/docs`.
- Identificadores en inglés: rutas, campos y valores de enums. Comentarios de código y mensajes de commit
  pueden ir en inglés.

## Reglas de extensibilidad (no romper)

- `Category.discipline` existe aunque hoy solo se use `SPARRING`. No eliminar el campo ni
  asumir que solo habrá un valor posible.
- `Match`/`RoundScore` son específicos de combate (sparring). Si se agregan Poomsae o
  Rompimiento, **no reusar estas tablas** — crear modelos de resultado propios
  (`PoomsaeScore`, `BreakingAttempt`) que cuelguen de `Category`/`Registration`.
- Los pesos, edades y grupos de grado salen de la estructura de cada torneo
  (`app/services/category_structure.py`), editable en `draft`. La Copa Diamante es solo el valor inicial: no
  hardcodear sus números en otra regla.
- `Athlete.ci` es opcional (hay niños sin CI) y único cuando se informa.
- `Club` es una entidad propia (`id`, `name`). `Athlete.club_id` es una FK obligatoria — el
  club es un atributo fijo del atleta, no algo que se elija por torneo/inscripción.
- `RoundScore` no tiene penalizaciones todavía; si se agregan, es aditivo (columnas nuevas),
  no un rediseño.
- Podio y ranking solo recorren llaves de categoría (la exhibición no suma) y Festival no entra al podio. Los puntos
  del ranking salen del torneo (`points_*`): no hardcodear 7/3/1/1/7.
- Una regla de negocio se extrae en cuanto aparece la segunda copia. Nunca renombrar algo ya publicado
  en la API.

## Git

- Commitear, abrir el PR a `dev` y mergearlo no necesita orden del usuario: se hace al cerrar cada sub-paso
  verificado, con la skill `commit`. Nunca se commitea directo en `dev`: cada cambio va en su rama y su PR (CI con
  SQLite y Postgres). Una versión entera se orquesta con la skill `fabrica`.
- A `main` se llega solo con el PR que abre y mergea el usuario (el merge es el deploy).
- Tags `vX.Y.Z`: los crea el usuario; nunca mover ni borrar uno publicado. Procedimiento: `/release`.

## Entorno

- WSL Ubuntu-22.04 (nunca `/mnt/c/...`), Python 3.10 (no asumir 3.12), `docker compose` sin guion.
- Si Docker no resuelve DNS (pasa tras un `wsl --shutdown`):
  `sudo bash -c 'echo "nameserver 8.8.8.8" > /etc/resolv.conf'`.
