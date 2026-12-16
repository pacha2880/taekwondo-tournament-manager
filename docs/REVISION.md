# Revisión de código y reglas (2026-12-16)

Observaciones de una revisión hecha con varios subagentes en paralelo sobre `dev` @ `a994897` (rama
`revision/simplificacion`). Es un documento de trabajo para quien retome el repo (persona o Claude): cada punto dice
dónde está, por qué importa y qué se propone. **Nada de esta lista está decidido**: lo que se adopte pasa a
`DECISIONS.md` o al `BACKLOG.md` y se borra de acá; lo descartado, también se borra (con su porqué en DECISIONS si
vale la pena).

## Qué cambió en la rama

| | Antes | Después |
|---|---|---|
| Tests recogidos por pytest | 1194 (1171 pasan, 23 skip) | 323 (300 pasan, 23 skip) |
| Líneas de `tests/` | 14 805 | ≈ 12 000 |
| Líneas de `app/` | 7 726 | ≈ 7 460 (−3,4 %) |
| Cobertura de `app/` (líneas y ramas) | 98 %: 48 líneas y 25 ramas sin cubrir | 99 %: 41 y 18 |
| Suite completa (`-n 4`) | 66 s | 29 s |

- **Tests.** Se fusionaron los tests que armaban el mismo escenario, los recorridos de inventario (ids fuera de int4,
  rutas sin token, CORS, `/docs`) pasaron a un test que junta los casos rotos y los compara con `[]`, y se borró lo
  redundante. Se verificó línea por línea que ningún test borrado era el único que cubría una línea o rama de
  `app/`, y no se debilitó ninguna afirmación (códigos exactos, `detail`, valores). `tests/simulation` y
  `tests/chaos` no se tocaron.
- **Código.** El contrato no cambió: el OpenAPI generado es idéntico byte a byte (incluye summaries y descripciones) y
  el DDL de `Base.metadata` también. Lo nuevo:
  - `app/api/_common.py`: `get_or_404`, `lock_and_reread_or_404` (bloquea el torneo y relee la fila),
    `commit_and_refresh`, `reject_emptied` y `errors_as_http`.
  - `lifecycle.py`: las reglas de estado son una tabla (`_allowed_in`) y `tournament_with_results_or_404`.
  - `registration_rules.move_registration` e `initial_weigh_in_status` (mover una inscripción estaba copiado).
  - `Match.opponent_of`, `Match.side_ahead`, `Match.has_both_athletes`, `brackets.next_match_of`,
    `queue.is_pending` (copias entre `scoring` y `corrections`).
  - `clock.utc_now_naive()` (la hora UTC sin zona estaba copiada 7 veces).
  - `schemas.OrmRead` (17 copias de `from_attributes`), validadores `no_repeats` y `max_decimals`; se borró una
    `RegistrationCategoryUpdate` definida dos veces.
  - `models.py`: los tipos y `nullable=` que ya dice `Mapped[...]` se sacaron (la convención está en
    `docs/DECISIONS.md`, 2026-12-16).
- **Por qué no se llegó al 10 % de código.** Un tercio de `app/api` son decoradores (summary, description,
  responses) y casi todo `schemas.py` son descripciones del OpenAPI: son contrato con el frontend de Kike. Del código
  restante se sacó la duplicación real; seguir recortando era apretar a costa de legibilidad. Si se acepta mover
  textos largos de `/docs` a `docs/API.md` (cambio de contrato menor, avisar a Kike), ahí hay otro 5–8 %.

## Reglas de negocio

Prioridad: **A** alta (afecta resultados o bloquea un torneo real), **M** media, **B** baja.

### Medallas y ranking

1. **(A) Un oro sin pelear vale 7 o 1 punto según cuántos se inscribieron.** `start` sortea toda categoría con 2+
   inscritos contando `disqualified` y `no_show` (`app/api/tournaments.py`, `start_tournament`); el campeón de esa
   llave suma `points_gold` aunque todas sus victorias sean walkovers (DECISIONS 2026-11-30), y el único inscrito suma
   `points_without_fight` (`results.py`). `tests/test_podium_rules.py` fija el caso. Con la inscripción pública de la
   0.13, inscribir un «fantasma» que no viene convierte 1 punto en 7. **Propuesta:** sortear solo a los habilitados
   (llave con 2+ habilitados); o, si se quieren ver los descalificados en la llave, que el ranking decida oro / sin
   pelea por «¿peleó o ganó por retiro algún combate?» y no por «¿hay llave?».
2. **(A) El ranking usa el club actual del atleta.** `club_ranking`, podios y premiación leen `Athlete.club_id` al
   momento, el club se puede cambiar libremente (también desde la cuenta, `api/account.py`) y `club_id` no está en
   `FIELDS_THAT_AFFECT_CATEGORY`. Un traspaso reescribe el ranking de torneos ya finalizados, y una cuenta puede mover
   a un medallista a otro club en pleno torneo. **Propuesta:** `Registration.club_id` (aditivo) fijado al inscribir;
   `409` al cambiar el club con inscripciones en `weigh_in`/`in_progress`; test de que el ranking de un torneo
   finalizado no cambia al editar al atleta.
3. **(A) Festival suma 7 puntos por niño inscrito, venga o no.** Festival nace `not_required` y nunca pasa a
   `no_show`. Un club con 30 niños de Festival le gana a uno con 4 campeones. **Propuesta:** marcar asistencia en la
   mesa de pesaje (sin balanza) y que `start` pase a `no_show` al ausente; confirmar con Abel si el 7 por defecto es
   intencional.
4. **(M) Un solo bronce.** WT y casi todos los torneos dan dos bronces; hoy el otro semifinalista queda 4.º según con
   quién se cruzó (`awards.py`, API.md «Podio»). La 0.14 copia el bronce único a poomsae. **Decidir antes de construir
   las medallas de poomsae** (p. ej. `bronze_count ∈ {1, 2}` del torneo, editable en `draft`).
5. **(M) Separación de clubes y byes.** Los compañeros de club solo se separan en la primera ronda y los byes van primero
   a los clubes con más habilitados (`brackets.py`, DECISIONS «Llaves»). La práctica habitual separa por mitades y
   cuartos, y dar el bye siempre al club grande es un sesgo que los entrenadores ven. **Propuesta:** separar por
   mitades/cuartos con `seeding_order` y byes al azar; si se mantiene, escribir el porqué en DECISIONS.
6. **(M) La descalificación disciplinaria cuenta como «perdió peleando».** `forfeit` con `disqualification` y rounds
   deja el combate `finished` y el sancionado puede llevar plata o bronce (`scoring.py`). WT distingue la pérdida por
   penalizaciones de la expulsión por conducta. **Propuesta:** un motivo «expulsión» que lo saque del podio y la
   premiación, o al menos documentarlo.
7. **(B) Desempate final del ranking por nombre del club**: arbitrario; mejor posición compartida.

### Poomsae (0.14.0, antes de implementar)

8. **(A) Inscripciones de poomsae empiezan en `pending` y `start` las pasaría a `no_show`.**
   `registration_rules.initial_weigh_in_status` solo marca `not_required` a Festival; BACKLOG 0.14 dice que poomsae
   no se pesa. Arreglo de una línea cuando exista `is_poomsae`.
9. **(A) Puntos del código que asumen «sin llave = único inscrito» o «una inscripción por torneo»** y se romperían en
   silencio con poomsae: el movimiento automático de inscripciones (`athlete_updates`, elige entre **todas** las
   categorías: un cambio de peso puede mover una inscripción de combate a poomsae), `results._category_medals` y
   `club_ranking` (oro de poomsae caería como «sin pelea»), `exhibition_candidates`, `awards._places_by_registration`,
   el `if` de sorteo en `start`, la regla de una inscripción por torneo (`registration_rules`) y la clave de
   `sync_categories` (`category_structure.py`), que no incluye `discipline`. **Propuesta:** un predicado
   `category.is_poomsae` explícito en cada lugar con su test, e invariante del simulador «a lo sumo una inscripción
   por modalidad». Los carriles A y B tocan `results.py` en paralelo: coordinarlos.
10. **(A) No hay «no se presentó» en poomsae y `finish` queda bloqueado.** `finish` da `409` si falta un puntaje y no
    hay acción para marcar ausencia o retiro (el admin solo retira hasta `weigh_in`). El primer ausente deja el torneo
    imposible de finalizar. **Propuesta:** estado de la inscripción de poomsae (`no_show`/`withdrawn`/
    `disqualified`) que marca la mesa, y `finish` exige puntaje **o** estado.
11. **(A) El puntaje del desempate reemplaza al original y desordena a terceros.** A = B = 7,50, C = 7,40; desempate
    A 7,20 / B 7,30 → A y B quedan debajo de C. Además el `422` bloquea cargar el segundo 7,50 hasta hacer el
    desempate. **Propuesta:** `tiebreak_score` aparte, ordenar por (puntaje, desempate), «desempate pendiente» que
    `finish` exige resuelto.
12. **(A) Los mínimos de medalla solo se aplican al único inscrito y nacen nulos.** Con un fantasma inscrito el mínimo
    desaparece; con mínimos nulos un poomsae sin rival da 7 puntos y un combate sin rival 1. **Propuesta:** aplicar el
    mínimo según los competidores con puntaje, y que el único con mínimos nulos sume `points_without_fight`.
13. **(M) Un solo puntaje por inscripción, sin rondas de corte ni orden de salida.** Si Abel no los usa, escribirlo
    como descarte; si podría, agregar `phase` (default `final`) ahora que la tabla es nueva.
14. **(B) Repetir el `PUT` del puntaje con el mismo valor da `409`.** Con mala señal la mesa reenvía y llama al admin
    por nada: mismo valor → `200`.
15. **(B) Corregir a `null` y recargar reinicia el plazo de corrección** (BACKLOG 0.14), contra DECISIONS 2026-12-10
    («desde la carga original»). Guardar `first_recorded_at`.

### Día del evento

16. **(A) `finish` corta el plazo de reclamos de las finales.** Solo exige que no queden combates; finalizar 2 minutos
    después de la final quita los 30 minutos de corrección justo donde más medallas se mueven. **Propuesta:** `409`
    mientras algún resultado esté dentro de `correction_window_minutes`, o `?force=true` explícito.
17. **(M) Carrera entre `start` y el pesaje.** El pesaje bloquea solo la inscripción (`get_registration_for_weigh_in`
    en `api/registrations.py`) y `close_weigh_in` (`registrants.py`) lee sin bloqueo y sobrescribe: un pesaje
    confirmado mientras corre `start` puede quedar `no_show`. **Propuesta:** el pesaje bloquea primero el torneo
    (respetando el orden torneo → inscripción) y un caso en el modo caos.
18. **(M) Después de `start` no hay corrección de categoría.** La mesa de inspección es donde se descubre la categoría
    o el grado equivocado. **Propuesta:** mover y re-sortear una categoría mientras ningún combate real de su llave
    tenga rounds o resultado, con bitácora.
19. **(M) Round empatado → `422`: la mesa tiene que falsear el marcador.** En WT el round empatado se decide por
    criterios o superioridad. **Propuesta:** aceptar el empate con `decided_by: superiority` (aditivo).
20. **(M) Poomsae y Festival no ocupan tiempo de área.** Las horas estimadas de combate quedan adelantadas y un atleta
    puede ser llamado a la vez en dos áreas. **Propuesta:** un bloque de tiempo por categoría en la cola del área.
21. **(B) Torneo de un solo día y un solo pesaje.** Dejarlo escrito como límite en DECISIONS.
22. **(B) Corrección bloqueada por un walkover.** `corrections.py`: «el siguiente combate ya se peleó» = tiene rounds
    o no está pendiente; un siguiente cerrado solo por walkover bloquea corregir el anterior. Si es lo buscado,
    escribirlo.
23. **(B) Torneo `finished` todavía acepta cambiar `date` (mismo año) y `location`** (`api/tournaments.py`):
    reescribe la historia publicada.

### Inscripciones, cuentas y menores

24. **(M) Peso declarado único por atleta.** Con dos torneos abiertos, actualizar el peso pensando en uno mueve la
    inscripción del otro (`athlete_updates`). Guardar el peso declarado en la inscripción o limitar el `PATCH` a un
    torneo.
25. **(M) Vincular un atleta lo pasa de cuenta en silencio** (DECISIONS 0.13): el padre puede perder acceso a los
    datos de su hijo y otra cuenta pasa a ver CI y fecha de nacimiento. **Propuesta:** correo a la cuenta anterior por
    la bandeja y registro de quién vinculó.
26. **(B) Editar un atleta tras un torneo terminado** cambia lo que muestra el historial (ninguna instantánea del
    atleta queda en la inscripción).
27. **(B) Privacidad de menores en lo público.** Nombre completo, club y «descalificado» visibles sin token; el `409`
    por CI repetido sirve para averiguar si un CI existe (sin límite de intentos). Evaluar iniciales para menores y
    revisarlo contra la ley boliviana de niñas, niños y adolescentes.

## Riesgos de código

- **Carrera intermitente peso ↔ inscripción** (Postgres): `tests/chaos/test_concurrent_accounts.py`
  (`test_weight_patch_at_once_with_a_registration_...`) a veces deja una inscripción (`assert 1 == 0`). Falló el
  2026-12-10 en `0.13.0/admin-corrige` y el 2026-12-16 en el PR #40, sin cambio de lógica entre medio. Sospecha:
  `apply_athlete_update` decide qué torneos bloquear con las inscripciones leídas antes de bloquear al atleta (si la
  inscripción entra justo antes, su torneo queda sin bloquear), o el atleta con 50 kg encaja en otra categoría y la
  inscripción se mueve en vez de retirarse. Falta reproducirla y arreglarla.
- **500 en vez de 409 con altas simultáneas**: `api/clubs.py` y `ensure_ci_is_free` (`services/athlete_updates.py`)
  revisan «libre» antes de insertar sin capturar `IntegrityError` (`team.py` y `accounts.py` sí lo hacen).
- **Tope de 200 atletas por cuenta** (`api/account.py`) se cuenta sin bloqueo: dos altas a la vez lo pasan por uno.
- **Quién hace commit está mezclado**: `scoring`, `registration_rules` y `apply_athlete_update` commitean dentro del
  servicio; `corrections`, `queue`, `awards` y `team` dejan el commit al router. Un flujo con dos servicios que
  commitean suelta el bloqueo del torneo a mitad. Propuesta: commitea siempre el router.
- **Reglas en routers**: `start_tournament` (qué categorías llevan llave) y la validación de campeones de
  `exhibition.py` deberían vivir en `services`.
- **`Bracket.generated_at` usa `default=datetime.utcnow`** (`models.py`): deprecado (la mayoría de los warnings de la
  suite) e ignora el fixture `clock`. Pasarlo a `clock.utc_now_naive` cambia su valor bajo el reloj falso: revisar
  los tests de llaves al hacerlo.
- **`live_board._history` / `_events` son globales por id de torneo**: los tests reusan ids; si alguien reinicia la
  versión por test, la caché se filtra entre tests. Limpiarlos en un fixture autouse.
- **`mailer.py` copia el `message` de Brevo** al error que termina en `last_error` y en el log; si Brevo devolviera la
  clave ahí, se filtraría.
- **Inconsistencia de contrato**: «el combate todavía no tiene ambos atletas» da `400` al cargar un round y `409` al
  cargar un retiro (`api/matches.py`). No se cambia sin avisar a Kike; documentarlo en API.md.
- **«En combate» no es un estado**: un combate con rounds sigue `status=pending`; fácil de malinterpretar en el
  frontend. Un campo derivado (`in_combat`) sería aditivo.
- **Escala**: `list_eligible_athletes` (`api/categories.py`) carga todo el padrón y filtra en Python.
- **Versión de Python**: el venv de esta revisión fue 3.13; CI y Docker usan 3.10. El código parsea como 3.10 (verificado con
  `ast.parse(feature_version=(3, 10))`), pero en local conviene el mismo 3.10.
- **`alembic check` en SQLite** falla por VARCHAR vs Enum en `matches.status` y `tournaments.status`: es de SQLite, no
  regresión (el CI lo corre en Postgres).

## Tests: deudas que quedaron

- Sin cubrir desde antes: el `except` de `closing_emails.run_once` (un torneo que falla no debe frenar a los demás),
  los `404` tras el bloqueo en `registration_rules` (solo con concurrencia real), errores de cabecera en
  `firebase_auth` y la rama de `mailer` sin `message`.
- `register_n_athletes` (`tests/conftest.py`) usa CI fijos y no afirma `201`: llamado dos veces en un test devuelve
  el JSON del `409` como si fuera una inscripción.
- `PROTECTED_SAMPLE` (`tests/test_api_auth.py`) es una lista a mano de 18 rutas; podría salir del OpenAPI como el
  test de ids. `PUBLIC_ENDPOINTS` y `OPTIONAL_TOKEN_ENDPOINTS` se importan desde otro archivo de test: moverlos a un
  módulo auxiliar.
- `tests/test_closing_emails.py` y el vigilante usan esperas reales de 0,3 s: riesgo de fallos intermitentes.
- Los tests fusionados recorren un torneo que avanza de estado: si una transición falla, el resto no corre; al sumar
  estados, extender esos recorridos.
- `started_bracket` (conftest) y `semifinals` (`schedule_fixtures.py`) se solapan; `awards` y `podiums` repiten
  `start_with`, `matches` y `play_round`.

## Contradicciones entre documentos

- `docs/API.md` (Podio) dice que nunca lleva medalla «quien se retiró antes de la final», y la línea siguiente (y
  DECISIONS 2026-11-30, `results.py`) dice que el que se retira en semifinal sí lleva bronce si nadie perdió peleando.
- DECISIONS marca como vigentes las entradas 2026-11-26 y «Reglas de la 0.13.0», pero partes quedaron reemplazadas
  por 2026-12-09/10 (editar el peso en pesaje; el movimiento automático en vez de retirar y reinscribir).
- `CLAUDE.md` dice «hoy solo se use SPARRING» y «Podio y ranking solo recorren llaves de categoría»: dejan de ser
  ciertas con la 0.14.
