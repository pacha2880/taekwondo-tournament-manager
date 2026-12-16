# Simulador de torneos

Juega torneos al azar por la API (draft → inscripción → pesaje → combates → podio y ranking) y verifica invariantes con
un oráculo que no importa `app` (regla: `.claude/rules/tests-aleatorios.md`). Todo sale de una semilla: la misma semilla
repite el mismo torneo.

## Correr

```bash
.venv/bin/pytest tests/simulation -q                  # diaria: las semillas de regresión + la 1 (~6 s)
SIM_SEEDS=200 .venv/bin/pytest tests/simulation -q    # semillas 1 a 200 (~6 s cada una; el CI corre 100)
SIM_SEED=123 .venv/bin/pytest tests/simulation -q     # solo esa; admite varias: SIM_SEED=7,12
```

Un fallo imprime la semilla y el comando para reproducirla. Cuando una semilla falló, se agrega a
`regression_seeds.txt` (una por línea, con un comentario) y corre siempre, aunque el bug se arregle. Un bug de la app
todavía sin arreglar se marca en `KNOWN_BUGS` de `test_simulation.py` (`xfail` con la semilla).

## Piezas

| Archivo | Qué hace |
|---|---|
| `generator.py` | Semilla → `TournamentSpec`: estructura de categorías, atletas y plan de pesaje de cada uno. No toca la base. |
| `driver.py` | `Simulation.run()` ejecuta las etapas por la API y verifica con `invariants`. Las decisiones al azar salen de `self.rng`. |
| `invariants.py` | El oráculo: funciones puras sobre el JSON de la API. `expected_*` calcula lo que debería responder; `check_*` falla con el porqué. |
| `reads.py` | `ReadingSimulation`: el `Simulation` más lecturas públicas al azar (cola con hora estimada, `/live`, «Mis combates»); es el que corre `test_simulation.py`. |
| `read_invariants.py` | Invariantes de esas lecturas (`R1` a `R5`): sin datos personales, la hora no baja dentro de un área, un terminado no tiene hora, «Mis combates» sin pases directos. |
| `team_actions.py`, `test_team_simulation.py` | Usuarios del equipo al azar (0.12.0): crea usuarios con roles, los edita y desactiva, y se loguea. Invariantes `U1` a `U5` (sin contraseñas ni hashes en las respuestas, el login trae los roles asignados, el mismo 401 siempre, los cambios valen con el token de antes, nunca 5xx). Mismas `SIM_SEEDS`. |
| `role_actions.py`, `test_role_simulation.py` | Permisos por rol al azar (0.12.0): usuarios con uno o dos roles, sin token, admin del equipo y admin del `.env` hacen acciones al azar sobre un torneo chico en cada etapa. Invariantes `G1` a `G4`: lo permitido al rol nunca da 401/403, lo no permitido siempre da 403 (401 sin token), nunca 5xx, y una lectura pública responde igual con un rol no admin que sin token. El oráculo es `tests/permissions.py`. Mismas `SIM_SEEDS`. |
| `poomsae_scores.py`, `test_poomsae_scores_simulation.py` | Puntajes de poomsae al azar (0.14.0): carga con empates a propósito, correcciones dentro y fuera de plazo, clasificación y `finish`. Invariantes `P1` a `P8`: cargar da 200 solo sin puntaje ni empate, corregir respeta el plazo y los empates, la clasificación va ordenada y sin empates ni datos privados, la bitácora reconstruye cada valor anterior, `finish` solo pasa con todos los puntajes, el podio es el 1.º, 2.º y 3.º puntaje (`without_fight` falso), la premiación da a cada competidor su lugar de la clasificación y el ranking de clubes suma exactamente esas medallas con los `points_*` del torneo. Las categorías de poomsae las arma el test directo en la base. Mismas `SIM_SEEDS`. |
| `closing_emails.py`, `test_closing_emails_simulation.py` | Correos de cierre al azar (0.13.0): torneos con cuentas, atletas e inscripciones al azar; el reloj pasa las fechas límite (o el admin cierra) y el vigilante corre pasadas, a veces dos seguidas, con y sin Brevo (doble que falla al azar). Invariantes `E1` a `E6`: los correos de un torneo vencido salen exactamente una vez, uno por cuenta con inscritos; la lista de cada correo es la de sus atletas según el oráculo; sin CI, fecha de nacimiento ni peso; la bandeja no cambia en pasadas siguientes; un correo sale una sola vez; nunca 5xx. Mismas `SIM_SEEDS`. |
| `account_actions.py`, `test_account_simulation.py` | Cuentas al azar (0.13.0): varias cuentas con el doble de Firebase cargan atletas (a veces gemelos de otros, a veces con un CI repetido), los editan (con y sin confirmar el retiro), los inscriben en la categoría correcta o en una al azar, los retiran y husmean en lo ajeno; el admin las desactiva y reactiva. Invariantes `N1` a `N6`: una cuenta nunca ve ni toca datos de otra (`404`) ni recibe su nombre o CI, inscribir da `201` solo donde encaja según el oráculo, los parecidos son exactamente los esperados, un CI repetido no crea nada, nunca 5xx, y el admin ve lo mismo que el modelo. Mismas `SIM_SEEDS`. |
| `admin_corrections.py`, `test_admin_corrections_simulation.py` | El admin corrige hasta iniciar al azar (0.13.0): con el torneo en pesaje inscribe tarde, retira, edita atletas (con y sin confirmar el retiro), cambia de categoría y pesa; después inicia. Invariantes `X1` a `X5`: inscribir da `201` solo donde encaja y nace `pending`/`not_required`, todas las inscripciones encajan según el oráculo, editar a uno que deja de encajar es `409` hasta confirmar, cambiar a una categoría donde no encaja es `422`, y tras iniciar todo da `409`. Mismas `SIM_SEEDS`. |
| `corrections.py` | `CorrectingSimulation`: la `ReadingSimulation` más abandonos con rounds, descalificaciones de la mesa y correcciones del admin (válidas, inválidas, fuera de plazo y con el torneo terminado). Es la que corre `test_simulation.py`. |
| `correction_invariants.py` | Oráculo de las correcciones (`C1` a `C6`) y de `win_method` (`K1`): la bitácora reconstruye el valor anterior, la llave queda consistente, nada responde 5xx. |
| `modality_actions.py`, `test_modality_simulation.py` | Las dos modalidades al azar (0.14.0): atletas que se inscriben en combate y/o poomsae del mismo torneo, se pesan e inician. Invariantes `M1` a `M5`: inscribir da `201` solo donde encaja (el peso solo cuenta en combate), `409` si ya está en esa categoría o en otra de la modalidad y `422` si no encaja; a lo sumo una inscripción por modalidad y atleta; poomsae nace `not_required`, no se pesa y no aparece en `not_weighed_in`; poomsae no tiene llave ni entra a la cola; nunca 5xx. Mismas `SIM_SEEDS`. |
| `test_simulation.py` | Parametriza por semilla y fija el sorteo de las llaves (único punto donde toca `app`). |

## Registro de invariantes

Cada aserción lleva su código en el mensaje de error. Los códigos viven en el driver y en `invariants.py`:
`L` ciclo de vida y 500, `I` inscripción y elegibilidad, `W` pesaje, `B` llaves, `P` combates y retiros,
`T` fin, podio y ranking, `F` fases del combate e inspección (`tests/simulation/phases.py`), `H` hora real de fin, `U` usuarios del equipo (`team_actions.py`), `G` permisos por rol (`role_actions.py`), `N` cuentas (`account_actions.py`), `Q` áreas y cola (`queue_invariants.py`; las acciones del admin sobre la cola están en
`queue_actions.py`, con su propio `rng` para no cambiar lo que ya sortea cada semilla), `X` el admin corrige en el pesaje (`admin_corrections.py`), `E` correos de cierre (`closing_emails.py`), `A` premiación y acta (`award_invariants.py`; las acciones de la mesa de premiación, en `award_actions.py`, también con su propio `rng`).

## Cómo sumar una acción (lo que puede hacer un usuario)

1. Agregá un método al `Simulation` en `driver.py` y llamalo desde la etapa que corresponda (`run()` define el orden).
   Usá `self.api.post/get/call(..., expected=<status>)`: ya falla ante un 500 o un `detail` que no es texto.
2. Lo que se decide al azar sale de `self.rng`, nunca de `random` a secas; así la semilla lo repite.
3. Si la acción necesita datos nuevos (áreas, roles, cuentas), el generador los produce en `TournamentSpec`.
4. Un caso de rechazo (409/422) se prueba con `expected=` y el código del invariante en el mensaje del assert (el
   código no lleva comentarios).

## Cómo sumar un invariante (lo que siempre se cumple)

1. Escribí una función pura en `invariants.py` que reciba el JSON de la API (nunca importes `app`): `check_<regla>`
   si solo verifica, `expected_<cosa>` si calcula lo esperado y el driver compara.
2. Deducí la regla del backlog o de `docs/API.md`, no del código de la app.
3. Llamala desde el driver en cada etapa donde deba valer (por ejemplo tras cada combate, en `refresh`).
4. Mensaje de error con el código y los datos que hacen falta para entender el fallo sin depurar.

Un bloque nuevo del backlog no está terminado sin sus acciones e invariantes aquí.
