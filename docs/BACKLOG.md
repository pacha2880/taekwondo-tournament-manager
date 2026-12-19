# Backlog

Lo aceptado y ordenado en versiones. Las versiones ya liberadas están en [`CHANGELOG.md`](../CHANGELOG.md).

## Cómo se usa

- **Notion, [Pedidos e ideas](https://app.notion.com/p/542c165c4b604d2aa3901cd55d86d24c):** pedidos del cliente e
  ideas por decidir, con el texto original de cada reunión. Lo leen el cliente y el equipo del frontend.
- **Este archivo:** solo lo aceptado, en versiones y con el detalle técnico. Cada ítem enlaza a su fila de Notion;
  la fila pasa a «Aceptado» y anota la versión. El texto no se copia de un lado al otro.
- **[`DECISIONS.md`](DECISIONS.md):** el porqué de cada decisión técnica.

Reglas de cada versión: `pytest` en verde (SQLite en local; Postgres lo corre el CI del PR); migraciones según
[`.claude/rules/migraciones.md`](../.claude/rules/migraciones.md); los cambios incompatibles de la API se juntan en la versión, y cada cambio de la API se le avisa al frontend externo
en Notion apenas llega a `dev` (después del push; ver la skill `commit`). **Solo API:** la interfaz es el frontend externo.

## 0.10.1 — Arreglos de concurrencia y simulador

Integra dos sesiones de diseño que están sin commitear en sus worktrees (refinamiento del 2026-12-01).

- [x] **Concurrencia** (worktree `adoring-kilby-90b29a`, «modo caos»):
  - Problema: con Postgres y requests repetidos a la vez, `start` respondía 500 (sorteaba dos veces), y el
    pesaje y `finish` se aceptaban dos veces.
  - Arreglo: `SELECT … FOR UPDATE` en las acciones de estado, la inscripción, los rounds y el retiro.
  - Con inscritos, la fecha del torneo no puede pasar a otro año (409).
  - Incluye las pruebas de caos (Hypothesis), que quedan fuera de la suite diaria.
- [x] **Simulador de torneos** (`tests/simulation/`, guía en su `README.md`):
  - Juega torneos al azar por la API, con semilla reproducible y un oráculo que no importa `app`.
  - Solo toca tests y docs. La suite diaria corre la semilla 1 y las de regresión; el CI, 100 semillas (`SIM_SEEDS`).
  - [ ] Pendiente: correrlo contra el servicio `dev` por HTTP.

## 0.11.0 — Pantalla pública y cola del día del evento

El día del evento va antes que Firebase (refinamiento del 2026-12-01; el porqué está en `DECISIONS.md`).

Parte de la sesión de diseño de la pantalla pública (worktree `elated-borg-4d2ccd`), que ya trae:
- áreas y cola manual;
- marcador en vivo, **que se quita al integrarla**: la mesa carga cada round al terminarlo;
- `GET /tournaments/{id}/live` con ETag y `/live/stream` con SSE.

A eso le suma lo que falta. Todo es aditivo: el `status` del combate no cambia. Lo que ve Abel está en
[`para-abel/pantalla-publica-y-cola.md`](para-abel/pantalla-publica-y-cola.md).
[Notion](https://app.notion.com/p/424fae3be03b816cb6b4d0d4ac47579e)

- [x] **Áreas de competición** (nombre y color), flexibles en cualquier estado del torneo: crear, editar y borrar.
  - Un torneo nuevo arranca con 2 áreas (Abel: según el campeonato hay 1 a 3; el club suele armar 2).
  - Borrar un área con combates pendientes pasa cada categoría entera al final del área con menos carga, en el
    mismo orden.
  - Un combate en curso impide borrarla (409).
- [x] **Área de cada categoría**, la elige el admin (pedido de Abel: «infantiles en el área 1, mayores en el 2»,
      sin mover combates de a uno):
  - La categoría tiene un área. Se asigna de a muchas: por división de edad, por género o categorías sueltas.
  - Cambiar el área de una categoría con combates pendientes los pasa al final de la nueva área, en el mismo orden.
- [x] **Reparto al iniciar**:
  - Cada categoría pelea entera en su área. Las que no tienen área se reparten solas, equilibrando la cantidad de
    combates entre áreas.
  - Dentro del área, los combates se ordenan por fase de la llave: los de la primera fase de todas sus categorías,
    después los de la siguiente, hasta las finales (no categoría por categoría).
  - Después el admin mueve combates entre áreas y reordena la cola. Reordenar reemplaza de una vez el orden de un
    área, con bloqueo.
- [x] **Exhibición en la cola**: una llave de exhibición nueva va al final del área que indique el `POST`
      (`area_id`); sin él, al final del área con menos carga. El admin la puede mover.
- [x] **Fases del combate**, en un campo aparte de `status`:
  1. `pending`: en la cola.
  2. `called`: llamado a la mesa de inspección, que es una sola para todas las áreas. El inspector marca a cada lado
     (rojo y azul) como inspeccionado.
  3. `ready`: se cumple solo cuando los dos lados están inspeccionados; nadie lo marca.
  4. En combate: desde el primer round cargado. No hay botón «iniciar» por ahora.
  5. Terminado: el `status` final.

  Quien pasó el pesaje y no se presenta al llamado es el retiro de la 0.10.0 (WT, Art. 16).
  [Notion](https://app.notion.com/p/415fae3be03b8180a362fde6c857ac45)
- [x] **Hora estimada** de cada combate, calculada al leer (no se guarda):
  - [x] La hora real de fin (`finished_at`) se guarda y se borra al deshacer un retiro.
  - Parte de la hora de inicio de los combates, un campo nuevo del torneo editable hasta iniciarlo, y suma la
    duración de los combates anteriores de su área.
  - La duración es una por torneo: 10 min por defecto, editable en `draft`. Los byes y walkovers duran 0.
  - Se guarda la hora real de fin de cada combate (al cargar su último round o su resultado). Lo que sigue en el área
    se recalcula desde ahí. No hay hora real de inicio, porque no hay botón «iniciar».
- [x] **«Mis combates»**, público: los combates de un atleta y los de un club, con área, número, hora estimada, fase y
      resultado. Sin datos sensibles; los nombres van completos, como en el resto de lo público.
- [ ] La cola es solo de combates: poomsae no entra (la categoría entera se hace de una vez).
- [x] **SSE que escale** (pedido de la sesión de la pantalla pública):
  - Los eventos del stream se calculan una vez por versión y se comparten entre clientes. Van en una caché chica
    por torneo: `{(versión_previa, versión_nueva): eventos ya serializados}`.
  - Un cliente que quedó muy atrás recibe un snapshot completo.
  - Opcional: un evento de asyncio por versión en vez de sondear cada 0,5 s. El commit ocurre en el threadpool, así
    que hay que avisar al event loop de forma thread-safe; si complica, se queda el sondeo.
  - Sin cambios de contrato.
  - Verificar con carga local: uvicorn limitado a ~0,1 CPU, 300 clientes SSE y un punto por segundo. Objetivo:
    p95 < 1 s del punto al cliente.
- [ ] El bloqueo de filas de la 0.10.1 en todos los endpoints nuevos que revisan el estado antes de escribir.
  - `POST /call`, `PUT /inspection` y `DELETE /call` ya lo usan (`_lock_match_or_404`: torneo primero, combate después).
- [ ] Operación del día del evento, sin código: el servicio de producción no puede dormirse (plan pago de Render ese
      día, o un ping) y necesita **al menos 0,5 CPU**: con 300 clientes del stream en vivo, la prueba de carga local
      (`scripts/load_test_live.py`, un round por segundo) dio p95 de 0,36 s sin límite de CPU, 0,73 s a 0,3 CPU y
      ≈3 s a 0,1 CPU emulada. El plan gratis (0,1 CPU) no alcanza para 300 pantallas.

### Tablas de casos de la 0.11.0

Nombres del esqueleto: `Area` (`name`, `color`), `Category.area_id`, y en `Match` `area_id`, `queue_position` (número
en la cola de su área, desde 1, contiguo), `phase`, `red_inspected`, `blue_inspected` y `finished_at`; en el torneo
`matches_start_at` y `match_duration_minutes`. **Pendiente** = combate en la cola con `status` `pending` y sin rounds;
**en combate** = `status` `pending` con algún round; **terminado** = cualquier otro `status`. **Carga** de un área =
sus combates `pending` sin rounds (sus pendientes). Las rutas son la propuesta para los carriles. Las reglas que el backlog no decía se
confirmaron el 2026-12-04 (`DECISIONS.md`).

#### Áreas y su borrado

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `POST /tournaments` | El torneo nace con 2 áreas: «Área 1» (`#1E88E5`) y «Área 2» (`#43A047`), en ese orden. |
| 2 | Migración sobre torneos existentes | Cada torneo en `draft` o `registration_open` (guardado; incluye el que ya pasó a `weigh_in` al vencer la fecha límite) queda con esas 2 áreas; uno ya iniciado o `finished`, sin áreas (no tiene cola). |
| 3 | `GET /tournaments/{id}/areas` | `200`, ordenadas por `id`, cada una con `id`, `tournament_id`, `name`, `color`. Público; `draft` sin token o torneo inexistente: `404`. |
| 4 | `POST /tournaments/{id}/areas` `{"name": "Área 3", "color": "#FB8C00"}` con token, en cualquier estado (de `draft` a `finished`) | `201` con el área. Sin token `401`; torneo inexistente `404`. |
| 5 | Crear o renombrar con el nombre de otra área del mismo torneo | `409`. El mismo nombre en otro torneo: `201`. |
| 6 | `color` que no es `#RRGGBB` (`"rojo"`, `"#12345"`), `name` vacío o de más de 60 caracteres | `422`. |
| 7 | `PATCH /areas/{id}` con `name` o `color` | `200`; lo que no se envía no cambia. Área inexistente `404`. |
| 8 | `DELETE /areas/{id}` de un área sin combates ni categorías | `204`. |
| 9 | `DELETE` de la única área del torneo | `409`. |
| 10 | `DELETE` de A1 con un combate en combate | `409`; no cambia nada. |
| 11 | `DELETE` de A1 (cola: x1, y1, x2, y2, de las categorías X e Y), A2 con carga 3, A3 con carga 1 | `204`. Las categorías se procesan en el orden de su primer combate en A1: X va al final de A3 (x1, x2) y queda con `area_id` = A3; con A2 y A3 en carga 3, Y va a A2 (empate: menor `id`) con y1, y2. Los números de cada cola quedan contiguos. |
| 12 | `DELETE` de A1 con una llave de exhibición pendiente | La llave se mueve entera como una categoría más, al final del área con menos carga. |
| 13 | `DELETE` de A1 con combates `called` o `ready` | Se mueven conservando la fase y las marcas de inspección. |
| 14 | `DELETE` de A1 con combates terminados | Los terminados quedan sin área (`area_id` y `queue_position` nulos). |
| 15 | `DELETE` de A1 antes de iniciar, con categorías asignadas | Esas categorías quedan sin área y se reparten al iniciar. |

#### Área de cada categoría y asignación de a muchas

`PUT /tournaments/{id}/category-areas` con `area_id` (o `null`) y un selector: `category_ids`, o `age_division_id`
y/o `gender`. Responde `200` con las categorías que cambiaron.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /categories` | Cada categoría trae `area_id`, nulo por defecto. |
| 2 | `{"area_id": A1, "age_division_id": <Infantil>}` | Todas las categorías de Infantil (los dos géneros, todos los grupos) quedan en A1. |
| 3 | `{"area_id": A2, "gender": "female"}` | Todas las categorías femeninas quedan en A2. |
| 4 | `{"area_id": A2, "age_division_id": <Junior>, "gender": "male"}` | Solo Junior masculino: los filtros se combinan con «y». |
| 5 | `{"area_id": A1, "category_ids": [3, 7]}` | Solo esas dos. |
| 6 | Sin selector, o `category_ids` junto con un filtro | `422`; no cambia nada. |
| 7 | Un `category_ids`, `age_division_id` o `area_id` inexistente o de otro torneo | `422`; no cambia nada. |
| 8 | `"area_id": null` | Las categorías quedan sin área (antes de iniciar, se reparten al iniciar). |
| 9 | En cualquier estado del torneo; sin token | `200`; sin token `401`, torneo inexistente `404`. |
| 10 | En curso: X en A1 con cola de A1 (x1, z1, x2) y de A2 (w1); asignar X a A2 | A1: z1; A2: w1, x1, x2. |
| 11 | Igual que 10, pero x1 está en combate | x1 se queda en A1 hasta terminar; solo pasan los pendientes. |
| 12 | Igual que 10, con un combate de X terminado | El terminado se queda en A1. |
| 13 | Asignar a una categoría el área que ya tiene | Su cola no cambia. |

#### Reparto al iniciar y orden por fase de la llave

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `start` con la categoría X en A1 | Todos los combates de X que entran a la cola quedan en A1. |
| 2 | Pases directos y combates que ya nacen terminados (`walkover`, `no_contest` por descalificados) | No entran a la cola: `area_id` y `queue_position` nulos. |
| 3 | Combates de una ronda posterior con un lado todavía por definir | Entran a la cola desde el sorteo. |
| 4 | A1 con X (3 combates); sin área: Z (7), W (3) y V (1) | Se reparten de la que más combates tiene a la que menos (empate: orden de `GET /categories`), cada una al área de menor carga (empate: menor `id`): Z → A2 (7), W → A1 (6), V → A1 (7). Z, W y V quedan con su `area_id`. |
| 5 | Categorías sin llave (un inscrito, Festival) | No suman combates; las sin área no cambian. |
| 6 | Orden en un área con X (llave de 4: 2 combates de ronda 1 y la final) e Y (llave de 8 con 5 atletas: 1 combate de ronda 1, 2 de ronda 2 y la final), X antes que Y en `GET /categories` | X r1 s0, X r1 s1, Y r1, X r2 (final), Y r2 s0, Y r2 s1, Y r3 (final): por `round_number`, después orden de categoría, después `slot`: la ronda se alinea desde la primera, no desde la final. |
| 7 | Después del reparto | En cada área, `queue_position` va de 1 a N; todos con `phase` `pending` y sin inspeccionar. |
| 8 | Un área sin categorías | Cola vacía. |

#### Exhibición en la cola

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `POST /tournaments/{id}/exhibition-brackets` con `"area_id": A2` | `201`; sus combates de la cola van al final de A2, por ronda y `slot`. |
| 2 | Sin `area_id` | Al final del área con menos carga (empate: menor `id`). |
| 3 | `area_id` inexistente o de otro torneo | `422`; no se crea la llave. |
| 4 | Pases directos de la exhibición | No entran a la cola. |
| 5 | `DELETE /exhibition-brackets/{id}` | Sus combates salen de la cola y los números del área quedan contiguos. |
| 6 | Mover un combate de exhibición | Igual que cualquier combate (tabla siguiente). |

#### Mover y reordenar

`POST /matches/{id}/move` `{"area_id": ...}` y `PUT /areas/{id}/queue` `{"match_ids": [...]}`; `GET /areas/{id}/queue`
lee la cola. Solo con el torneo `in_progress` (si no, `409`).

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /areas/{id}/queue` | `200` con todos los combates del área (terminados incluidos) por `queue_position`. Público; `draft` sin token `404`. |
| 2 | Mover m (pendiente) de A1 (a, m, b) a A2 (c) | `200`. A1: a, b (1 y 2); A2: c, m (m con número 2). |
| 3 | Mover a la misma área | Pasa al final de su área. |
| 4 | Mover un combate en combate, terminado o fuera de la cola (pase directo) | `409`. |
| 5 | Mover a un área inexistente o de otro torneo | `422`. Combate inexistente: `404`. |
| 6 | Mover un combate `called` o `ready` | Se mueve conservando la fase y las marcas de inspección. |
| 7 | Mover deja el combate al final del destino; no se elige posición | Para ubicarlo, reordenar después. |
| 8 | Reordenar A1 (t terminado en 1; a, b, c pendientes) con `[c, a, b]` | `200`: t, c, a, b. Los que no son pendientes conservan su número; los pendientes ocupan los demás en el orden enviado. |
| 9 | `match_ids` al que le falta un pendiente, o que trae uno de otra área, terminado o en combate | `422`; no cambia nada. |
| 10 | Un id repetido | `422`. |
| 11 | Dos reordenamientos del mismo área a la vez (Postgres) | El segundo espera al primero (bloqueo de fila del área); la cola queda igual a uno de los dos, nunca mezclada. |

#### Fases del combate e inspección

`POST /matches/{id}/call` llama, `DELETE /matches/{id}/call` deshace y `PUT /matches/{id}/inspection`
`{"red_inspected": bool, "blue_inspected": bool}` marca (lo que no se envía no cambia). Solo `in_progress` (si no, `409`).

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Cualquier combate leído | `MatchRead` trae `phase`, `red_inspected` y `blue_inspected`; el `status` no cambia de significado. |
| 2 | Llamar un pendiente con los dos atletas | `200`, `phase` `called`. Se pueden llamar varios a la vez, de cualquier área. |
| 3 | Llamar uno con un lado por definir | `409`. |
| 4 | Llamar uno ya `called` o `ready`, en combate o terminado | `409`. |
| 5 | Marcar rojo en un `called` | `200`, sigue `called`, `red_inspected` `true`. |
| 6 | Marcar azul después | `phase` `ready` (nadie lo marca a mano). |
| 7 | Desmarcar rojo en un `ready` | Vuelve a `called`. |
| 8 | Marcar en un `pending`, en combate o terminado | `409`. |
| 9 | `DELETE /call` de un `called` o `ready` sin rounds | `200`: `pending` y las dos marcas en `false`. Con rounds: `409`. |
| 10 | Cargar el primer round | El combate pasa a «en combate» (`status` `pending` con rounds); `phase` no cambia. |
| 11 | Cargar un round en un combate que no fue llamado | Se acepta, como hoy. |
| 12 | Retiro (`POST /forfeit`) de un combate `called` | Igual que en la 0.10.0: `walkover` del rival. |
| 13 | Combate terminado (cualquier `status` que no es `pending`: `finished`, `walkover`, `bye`, `no_contest`) | `phase` es `null`: la fase solo tiene sentido mientras el combate no terminó. Si se deshace el retiro, vuelve a leerse la fase guardada. |

#### Hora estimada

Torneo con `matches_start_at` `2027-05-10T13:00:00Z` y `match_duration_minutes` 10, salvo que se diga otra cosa.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Torneo nuevo | `matches_start_at` nulo, `match_duration_minutes` 10. |
| 2 | `PATCH` de `matches_start_at` en `draft`, `registration_open` o `weigh_in` | `200`; se lee en UTC (`...Z`). En `in_progress` o `finished`: `409`. Sin zona horaria: `422`. `null` la borra. |
| 3 | `PATCH` de `match_duration_minutes` en `draft` | `200`. En otro estado `409`; `0`, `61` o `null`: `422`. |
| 4 | Sin `matches_start_at` | `estimated_start_at` nulo en todos los combates. |
| 5 | Cola m1, m2, m3 pendientes, nada terminado | 13:00, 13:10 y 13:20. |
| 6 | m1 terminó a las 13:07 | m2 13:07, m3 13:17 (se adelantan). |
| 7 | m1 terminó a las 13:25 | m2 13:25, m3 13:35. |
| 8 | Hora = el último `finished_at` del área (o `matches_start_at` si no hay) + duración × combates no terminados antes en la cola. Cola a (pendiente), b (terminado 13:10), c | a 13:10, c 13:20. |
| 9 | m1 en combate, m2 pendiente, nada terminado | m1 13:00, m2 13:10: el que está en combate cuenta una duración entera. |
| 10 | Un terminado, un pase directo o un combate fuera de la cola | `estimated_start_at` nulo. |
| 11 | `finished_at` | Se guarda al cargar el round que decide el combate y al registrar un retiro (hora del servidor, UTC). No en un round que no decide, ni en pases directos, `walkover` automáticos o `no_contest` (duran 0). Se lee en `MatchRead`. |
| 12 | Deshacer un retiro | `finished_at` vuelve a nulo. |
| 13 | Reordenar o mover | Las horas se recalculan (se calculan al leer). Cada área se calcula aparte. |

#### «Mis combates»

`GET /tournaments/{id}/athletes/{athlete_id}/matches` y `GET /tournaments/{id}/clubs/{club_id}/matches`, públicos.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Atleta con un combate de ronda 1 definido | `200` con ese combate. El de ronda 2 aparece cuando el atleta llega a él. |
| 2 | Campos | Combate con área (`area_id`, `area_name`, `area_color`), `queue_position`, `estimated_start_at`, `phase`, `status`, rounds y ganador, nombres y clubes de los dos lados, y nombre de la llave. Nunca CI, fecha de nacimiento ni peso. |
| 3 | Orden | Por área (`id`) y `queue_position`. |
| 4 | Pases directos | No aparecen. Los `walkover` sí, con su resultado. |
| 5 | Combates de exhibición del atleta | Aparecen. |
| 6 | Club con dos atletas en el mismo combate | El combate aparece una vez. |
| 7 | Antes de iniciar | `200` con lista vacía. |
| 8 | Torneo en `draft` sin token, torneo, atleta o club inexistente | `404`. |

#### Pantalla en vivo (`/live`)

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /tournaments/{id}/live` | `200`, público: `tournament_id`, `tournament_name`, `status` y `areas` por `id`, cada una con `name`, `color`, `current_match` y `next_matches`. |
| 2 | Un área con un combate en combate | `current_match` es ese (el primero en la cola si hubiera más de uno); si no hay, `null`. |
| 3 | `next_matches` | Los pendientes del área por `queue_position`, cada uno con `phase` y `estimated_start_at`. |
| 4 | Marcador | No hay marcador en vivo: solo los rounds cargados (`round_scores`). |
| 5 | Repetir el `GET` con el `ETag` en `If-None-Match` | `304` sin cuerpo; después de un cambio del torneo, `200` con otro `ETag`. |
| 6 | `draft` sin token o torneo inexistente | `404`. |
| 7 | Antes de iniciar | Las áreas con `current_match` nulo y `next_matches` vacía. |
| 8 | `GET /tournaments/{id}/live/stream` | Al conectar, evento `snapshot`. Al cargar un round, evento `area` solo del área de ese combate. Al crear o borrar un área o cambiar el estado del torneo, `snapshot`. |
| 9 | Varios clientes en la misma versión | Los eventos se calculan una vez por par de versiones y se comparten (caché chica por torneo). |
| 10 | Un cliente que quedó atrás de lo que guarda la caché | Recibe `snapshot`. |
| 11 | Carga local: uvicorn a ~0,1 CPU, 300 clientes SSE, un round por segundo | p95 < 1 s del commit al cliente (verificación a mano, fuera de la suite). |
| 12 | Privacidad | Ni `/live` ni el stream traen CI, fecha de nacimiento ni peso. |

## 0.12.0 — Mesa, roles y correcciones

Lo que ve Abel está en [`para-abel/mesa-roles-y-correcciones.md`](para-abel/mesa-roles-y-correcciones.md).

- [x] **Roles** con el login actual, sin Firebase. Los usuarios los crea el admin, y se guardan en una tabla de
      usuarios independiente de quién emite el token. Un usuario puede tener varios roles (por ejemplo, inspector y
      pesaje). Cada acción queda con el usuario que la hizo. [Notion](https://app.notion.com/p/415fae3be03b8164b7b5e59d660226c7)
  - [x] Identidad: `POST/GET/PATCH /team-users`, login de esos usuarios y `GET /auth/me` (filas 1 a 11, 13 a 16 de
        «Usuarios y roles»). Permisos por endpoint (fila 12 en cada ruta) y «quién» (fila 17) hechos.
  - **Mesa de control:** una por área (Abel). Llama a los atletas al área y carga rounds y retiros. El rol no se
    ata a un área: cualquier mesa de control opera cualquier área y el frontend filtra (YAGNI).
  - **Inspector:** la mesa de inspección, una sola para todas las áreas. Marca a los inspeccionados.
  - **Pesaje:** solo el pesaje.
  - **Premiación:** ve el lugar de cada competidor en cuanto queda eliminado (1, 2, 3, 4, 5–8…) y marca que ya
    recibió lo suyo (medalla o certificado; qué se entrega lo decide la persona). Podio y ranking no cambian.
    Endpoints y permiso por rol hechos (`GET /tournaments/{id}/awards`, `PUT` y `DELETE /registrations/{id}/award`).
  - El admin puede todo. Solo el admin crea torneos.
- [x] **Corregir un combate ya cargado** (rounds o ganador), solo el admin, con bitácora (quién, cuándo y el valor
      anterior). Reemplaza a «editar un round».
  - Hasta 30 minutos después de cargado el resultado (Abel: es el plazo de los reclamos del jefe de Kwan). El plazo
    es un campo del torneo, 30 min por defecto, editable en `draft`. Pasado el plazo, 409.
  - Si cambia el ganador, la llave se corrige sola mientras el combate siguiente no se haya peleado; si ya se peleó,
    409.
- [x] **Lesión o abandono en medio del combate** (hoy el retiro exige cero rounds): los rounds cargados quedan y gana
      el rival. Y **motivo de la victoria**, lo mínimo: puntos, retiro o descalificación.
- [x] Datos para el acta imprimible: el frontend imprime; la API no genera `.docx`.
- Un round empatado sigue rechazándose (422): la mesa carga la diferencia (decisión del 2026-12-01).

### Tablas de casos de la 0.12.0

Nombres del esqueleto: `TeamUser` (`username`, `password_hash` con Argon2, `is_active`) y `TeamUserRole` (`user_id`,
`role`); el enum `TeamRole` (`admin`, `control_table`, `inspector`, `weigh_in`, `awards`); `MatchCorrection`
(`match_id`, `corrected_by`, `corrected_at`, `previous`); en el combate `win_method` (`points`, `withdrawal`,
`disqualification`) y `result_recorded_by`; en el round `recorded_by`; en la inscripción `award_delivered_at` y
`award_delivered_by`; en el torneo `correction_window_minutes` (30). **Usuario actual** = el admin del `.env`
(superadmin, sin fila en `team_users`) o un usuario del equipo activo; las columnas «quién» guardan su `username`.
**Resultado cargado** = el `finished_at` de la 0.11.0. **El siguiente ya se peleó** = tiene rounds o no está `pending`
(DECISIONS 2026-12-04). Las rutas son la propuesta para los carriles. Las reglas que el backlog no decía se
confirmaron el 2026-12-04 (`DECISIONS.md`, «Reglas de la 0.12.0»).

#### Usuarios y roles

`POST /team-users`, `GET /team-users`, `PATCH /team-users/{id}` y `GET /auth/me`; el login sigue siendo
`POST /auth/login`.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Login con el usuario y la contraseña del `.env` | `200` como hoy; la respuesta suma `roles: ["admin"]`. |
| 2 | `POST /team-users` `{"username": "mesa1", "password": "…", "roles": ["control_table"]}` con token de admin | `201` con `id`, `username`, `roles`, `is_active` (`true`). Nunca devuelve la contraseña ni el hash; el hash es Argon2. |
| 3 | `username` repetido, o igual al del admin del `.env` | `409`. |
| 4 | `roles` vacío, con un valor desconocido o repetido; `password` de menos de 8 caracteres; `username` vacío o de más de 60 | `422`. |
| 5 | Login de `mesa1` con su contraseña | `200` con el token (8 horas, como el del admin) y `roles: ["control_table"]`. |
| 6 | Contraseña equivocada, usuario inexistente o usuario desactivado | `401` «Usuario o contraseña incorrectos», el mismo mensaje en los tres casos. |
| 7 | `PATCH /team-users/{id}` con `password`, `roles` (reemplaza la lista entera) o `is_active` | `200`; lo que no se envía no cambia. Inexistente: `404`. |
| 8 | Un usuario desactivado con un token todavía vigente | `401` en su próximo request: los roles y `is_active` se leen de la base en cada request, no del token. |
| 9 | Roles cambiados con un token vigente | El próximo request ya usa los roles nuevos. |
| 10 | Usuario con `inspector` y `weigh_in` | Puede lo de los dos roles (unión). |
| 11 | Usuario del equipo con `admin` | Puede todo, igual que el del `.env`, incluso crear usuarios. |
| 12 | Token válido sin el rol que pide el endpoint | `403` «No tienes permiso para esta acción». Sin token o token inválido: `401` como hoy. |
| 13 | `GET /auth/me` con cualquier token | `200` con `username` y `roles`. |
| 14 | No se borran usuarios | Se desactivan (`is_active: false`): la bitácora y los «quién» siguen apuntando a un nombre que existió. |
| 15 | Los usuarios son del sistema, no de un torneo | El mismo usuario sirve en todos los torneos. |
| 16 | Lectura con token opcional (torneos en `draft`, inscritos antes del Pesaje) con un token de un rol que no es `admin` | Se responde como sin token. |
| 17 | Quién hizo cada acción | Se guarda el `username` en: cada round (`recorded_by`), el retiro, abandono o descalificación del combate (`result_recorded_by`), cada corrección y cada entrega de premiación. El pesaje, el llamado y la inspección no lo guardan (ver «Más adelante»). |

#### Permisos por endpoint

✔ = puede. El admin (del `.env` o con el rol `admin`) puede todo. Con varios roles vale la unión. «Público» = sin
token; esas lecturas no cambian.

| Endpoint | Público | Mesa de control | Inspector | Pesaje | Premiación | Admin |
|---|---|---|---|---|---|---|
| `POST /auth/login`, `GET /health`, todas las lecturas públicas de hoy y de la 0.11.0 (torneos, categorías, clubes, llaves, combates, inscritos, podios, ranking, áreas, colas, `/live`, «Mis combates») | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `GET /auth/me` | | ✔ | ✔ | ✔ | ✔ | ✔ |
| Clubes, atletas (lectura y escritura), `eligible-categories`, `eligible-athletes` | | | | | | ✔ |
| Torneos: `POST`, `PATCH`, `open-registration`, `close-registration`, `start`, `finish`, `PUT category-structure` | | | | | | ✔ |
| Inscripciones: `POST`, `DELETE` | | | | | | ✔ |
| `GET /registrations` (trae pesos) | | | | ✔ | | ✔ |
| `POST` y `DELETE /registrations/{id}/weigh-in` | | | | ✔ | | ✔ |
| `POST /registrations/{id}/second-weigh-in` y `/disqualify` (la decisión tras el primer pesaje fallido) | | | | ✔ | | ✔ |
| Exhibición: candidatos, crear y borrar | | | | | | ✔ |
| Áreas: crear, editar, borrar; `PUT category-areas`; mover y reordenar combates (0.11.0) | | | | | | ✔ |
| `POST` y `DELETE /matches/{id}/call` (0.11.0) | | ✔ | | | | ✔ |
| `PUT /matches/{id}/inspection` (0.11.0) | | | ✔ | | | ✔ |
| `POST /matches/{id}/rounds`, `POST /matches/{id}/forfeit` | | ✔ | | | | ✔ |
| `DELETE /matches/{id}/forfeit` | | ✔ | | | | ✔ |
| `POST` y `GET /matches/{id}/corrections` | | | | | | ✔ |
| `GET /tournaments/{id}/awards`, `PUT` y `DELETE /registrations/{id}/award` | | | | | ✔ | ✔ |
| `GET /categories/{id}/scoresheet` (acta) | | ✔ | | | ✔ | ✔ |
| `/team-users` (todo) | | | | | | ✔ |

#### Corregir un combate

`POST /matches/{id}/corrections` `{"round_scores": [{"red_points": 8, "blue_points": 5}, …], "winner_id": …,
"win_method": …}` reemplaza el resultado entero; `GET /matches/{id}/corrections` lee la bitácora. Solo admin. Bloquea el
torneo y después el combate (orden de la 0.10.1).

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Combate `finished` por puntos, 10 min después de cargado, con rounds corregidos que no cambian el ganador | `200` con el combate. Los rounds quedan como los enviados (numerados desde 1), y la bitácora suma una fila con `corrected_by`, `corrected_at` y `previous` (`status`, `winner_id`, `win_method`, `forfeited_athlete_id` y los rounds de antes). |
| 2 | Sin `win_method` o con `points` | El ganador sale de los rounds, con la regla de `POST /rounds`: sin rounds empatados (`422`), y el último round es el que le da `rounds_to_win` a uno y no antes (si no, `422`). `winner_id` enviado y distinto al que sale de los rounds: `422`. |
| 3 | `win_method` `withdrawal` o `disqualification` | `winner_id` obligatorio y uno de los dos lados (`422` si no); los rounds pueden ser menos (incluso ninguno), sin empates. Queda como la tabla «Lesión, abandono y descalificación». |
| 4 | Corregir un `walkover` con `forfeited_athlete_id` (retiro o descalificación de la mesa) | Igual: el body dice el resultado nuevo. Un `walkover` automático (rival descalificado en el pesaje o sin rival), un `bye` o un `no_contest`: `409`. Un `pending`: `409` (no hay resultado que corregir). |
| 5 | Pasaron más de `correction_window_minutes` desde `finished_at` | `409` «Pasó el plazo para corregir este combate». Sin `finished_at` (resultado de antes de la 0.11.0): `409`. |
| 6 | Torneo `finished` | `409`: `finish` cierra las correcciones. Torneo no iniciado: no hay combates. |
| 7 | Cambia el ganador y el combate siguiente sigue `pending` sin rounds | `200`. El ganador nuevo ocupa el lugar del anterior en el combate siguiente; las marcas de inspección de ese lado vuelven a `false` (es otra persona). |
| 8 | Cambia el ganador y el combate siguiente ya se peleó (tiene rounds o no está `pending`, incluido un `walkover` en cascada) | `409`; no cambia nada. |
| 9 | Cambia el ganador de la final | `200`; el podio y el ranking se recalculan solos (se calculan al leer). |
| 10 | `finished_at` tras una corrección | No cambia: el plazo corre desde el resultado original, no desde la última corrección. |
| 11 | Dos correcciones seguidas | Dos filas en la bitácora, cada una con el valor de justo antes. |
| 12 | `GET /matches/{id}/corrections` | `200` con las correcciones por `corrected_at`, la más vieja primero. Combate inexistente `404`. |
| 13 | Usuario sin rol `admin` | `403`. |
| 14 | `correction_window_minutes` | El torneo lo trae; 30 por defecto. `PATCH` solo en `draft` (`409` en otro estado); de 1 a 240, `null` `422`. |
| 15 | Llave de exhibición | Igual que una de categoría. |
| 16 | `withdrawal` o `disqualification` con rounds que ya le dan `rounds_to_win` a un lado | `422`, salvo que ese lado sea el `winner_id`: el combate ya estaba ganado por puntos. |

#### Lesión, abandono y descalificación en medio del combate

Se reusa `POST /matches/{id}/forfeit`, que suma `win_method` (`withdrawal` por defecto, o `disqualification`) y deja de
exigir cero rounds.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Combate `pending` con 1 round cargado; `forfeit` del rojo (se lesionó) | `200`. Los rounds quedan; gana el azul y avanza; `status` `finished` (se peleó), `win_method` `withdrawal`, `forfeited_athlete_id` el rojo, `finished_at`; se guarda `result_recorded_by` (no se devuelve). |
| 2 | Igual, sin rounds | Como en la 0.10.0: `walkover`, ahora con `win_method` `withdrawal`. |
| 3 | `{"athlete_id": rojo, "win_method": "disqualification"}` (lo marca la mesa) | Igual que 1 o 2 según tenga rounds, con `win_method` `disqualification`. |
| 4 | Combate terminado, sin los dos atletas, o atleta que no es de los lados | `409`, `409` y `422`, como hoy. |
| 5 | Abandono con rounds en una semifinal o en la final | Perdió peleando (`finished`): puede llevar bronce o plata. La regla del podio no cambia. |
| 6 | `DELETE /forfeit` de un abandono con rounds | Vuelve a `pending` con sus rounds (en combate), sin ganador ni `win_method`; misma condición que hoy sobre el combate siguiente. |
| 7 | Un descalificado por la mesa | No cambia su inscripción ni el pesaje: solo pierde ese combate. |
| 8 | `withdrawal` o `disqualification` cuando los rounds ya cargados le dan `rounds_to_win` a un lado | No pasa al registrar (ese round ya terminó el combate); en una corrección, `422` salvo que ese lado sea el `winner_id` (Corregir, 16). |

#### Motivo de la victoria

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Cualquier combate leído | `MatchRead` trae `win_method`: `points`, `withdrawal`, `disqualification` o `null`. |
| 2 | El round que decide el combate | `points`, solo (nadie lo elige). |
| 3 | `forfeit` sin `win_method` | `withdrawal`, solo. |
| 4 | `forfeit` con `disqualification` | Lo marca la mesa. No hay otro modo de marcarla (salvo una corrección). |
| 5 | `bye`, `walkover` automático, `no_contest` y combates sin terminar | `null`. |
| 6 | Migración | Los `finished` que ya existen quedan `points`; los `walkover` con `forfeited_athlete_id`, `withdrawal`; el resto `null`. |
| 7 | Deshacer un retiro | `win_method` vuelve a `null`. |

#### Premiación

`GET /tournaments/{id}/awards`, y `PUT` / `DELETE /registrations/{id}/award` para marcar y desmarcar lo entregado.
Rol premiación o admin; torneo `in_progress` o `finished` (antes `409`).

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /tournaments/{id}/awards` | `200` con una fila por inscripción de cada categoría: atleta (nombre, club), categoría, `place_min`, `place_max`, `award_delivered`, `award_delivered_at`, `award_delivered_by`. Sin CI, fecha de nacimiento ni peso. Por categoría (orden de `GET /categories`) y lugar. |
| 2 | Atleta que sigue compitiendo | `place_min` y `place_max` nulos. |
| 3 | Perdió en la ronda r de una llave de R rondas en total (`bracket_rounds`), antes de semifinales | Lugar `2^(R-r)+1`–`2^(R-r+1)`: en una llave de 8, quien pierde en la ronda 1 es 5–8; en una de 16, 9–16. |
| 4 | Perdió una semifinal y la final no se definió | 3–4. Al definirse la final: 3 el bronce de `category_medals` y 4 el otro. |
| 5 | Oro y plata | 1 y 2, de `category_medals`: siempre coinciden con el podio. El podio de un solo bronce y el ranking no cambian. |
| 6 | Único inscrito de una categoría sin llave | 1 desde que se inicia el torneo. |
| 7 | Perdió por retiro (no se presentó) | Lugar de la ronda donde quedó eliminado, como los demás. |
| 8 | Descalificado del pesaje (`disqualified`, `no_show`) | Aparece con lugar nulo y no se le puede marcar entrega (`409`). |
| 9 | Festival | Aparece con lugar nulo y se puede marcar la entrega (todos reciben). |
| 10 | Llaves de exhibición | No aparecen (no suman, como en el ranking). |
| 11 | `PUT /registrations/{id}/award` de un eliminado | `200`; `award_delivered_at` (UTC) y `award_delivered_by`. Repetirlo no cambia nada (`200`). |
| 12 | `PUT` de alguien que sigue compitiendo | `409`. Inscripción inexistente `404`. |
| 13 | `DELETE /registrations/{id}/award` | `200`; vuelve a no entregado (un error de la mesa). |
| 14 | Qué se entrega (medalla o certificado) | No se guarda: lo decide la persona con el lugar a la vista. |

#### Datos para el acta

`GET /categories/{id}/scoresheet`. La API da los datos; el frontend imprime.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Categoría con llave | `200`: torneo (nombre, fecha, lugar), categoría (`name`), área, y cada combate por ronda y `slot` con los dos lados (nombre y club), rounds con puntos, ganador, `win_method`, `forfeited_athlete_id` y `finished_at`; al final los lugares (como en premiación). |
| 2 | Sin llave (un inscrito o Festival) | `200` con la lista de inscritos y sus lugares, sin combates. |
| 3 | Privacidad | Nunca CI, fecha de nacimiento ni peso. |
| 4 | Torneo sin iniciar | `409`. Categoría inexistente `404`. |
| 5 | Llave de exhibición | Sin acta. |

## 0.13.0 — Cuentas e inscripción pública

El login actual convive con Firebase: lo siguen usando el admin y el equipo del evento (0.12.0); Firebase es para las
cuentas de instructores, padres y atletas. Sin cambio incompatible para el frontend. Lo que ve Abel está en
[`para-abel/cuentas-e-inscripcion.md`](para-abel/cuentas-e-inscripcion.md).

- [x] **Cuentas con Firebase Auth** (crear cuenta con correo e iniciar sesión). La API verifica el token de
      Firebase. Los roles (admin, competidor y los de la 0.12.0) se guardan en nuestra base.
      [Notion](https://app.notion.com/p/415fae3be03b818d925eff564e07b1e8)
- [x] **Una cuenta maneja uno o varios atletas**: el instructor de un club con todos sus alumnos (lo más común, según
      Abel), un padre con sus hijos o el propio atleta.
  - La cuenta crea y edita sus atletas con la misma regla que el admin (retiro confirmado de las categorías donde ya
    no encaja). Ve solo los suyos.
  - Si el CI ya existe, la API lo rechaza con un mensaje para pedírselo al organizador, y el admin vincula ese
    atleta a la cuenta. Nunca se reclama solo con el CI.
- [x] **Inscripción pública**: con inscripciones abiertas, la cuenta elige entre las categorías en las que encaja el
      atleta (0.8.0). Queda inscrito al enviarla, sin aprobación. La cuenta retira a su atleta solo mientras sigan
      abiertas. El admin sigue inscribiendo a los atletas sin cuenta.
- [x] **El admin corrige hasta iniciar**: después del cierre y durante el pesaje, el admin puede editar cualquier
      atleta (género, grado…), inscribir, retirar y cambiar de categoría, porque «siempre hay algún error». Al iniciar
      (sorteo) se congela. Revisar qué permite hoy en `weigh_in`.
- [x] **Correo al cerrar inscripciones** con [Brevo](https://www.brevo.com) (300 por día gratis): cada cuenta recibe
      su lista de inscritos (atletas, categorías y modalidades) y el organizador una copia de cada lista. Sin correo
      por cada inscripción. Los correos de Firebase (verificación, contraseña) van aparte.
  - Sale en el momento en que vence la fecha límite, sin cron: un vigilante dentro del proceso revisa al arrancar y
    cada minuto los torneos vencidos sin enviar. Si el servicio estaba dormido, el primer request lo arranca y el
    vigilante revisa en ese momento (reemplaza al disparo por request, DECISIONS 2026-12-09). Una sola vez por torneo.
  - Sin la clave de Brevo en el entorno, los correos quedan en una bandeja que ve el admin, sin enviarse; el admin
    puede reintentarlos a mano.
- Pagos: no se registran (Abel: después del cierre, el instructor lo arregla con el organizador).
- [x] **Club de una lista**: el competidor elige entre los clubes existentes; si el suyo falta, lo crea el admin.
- [x] **Atletas duplicados sin CI**: el sistema avisa al cargar uno parecido, sin bloquear; el admin corrige los
      casos raros. El criterio de «parecido» se define acá.

### Tablas de casos de la 0.13.0

Nombres del esqueleto: `Account` (`firebase_uid` único, `email`, `name`, `is_active`, `created_at`); en el atleta
`account_id` (a lo sumo una cuenta); en la inscripción `registered_by_account_id` (nulo = la inscribió el organizador);
`OutboxEmail` (`tournament_id`, `account_id` nulo para la copia del organizador, `to_email`, `subject`, `body`,
`status`, `attempts`, `sent_at`, `last_error`, `created_at`) con el enum `OutboxStatus` (`pending`, `sent`, `failed`,
`held`); en el torneo `closing_emails_queued_at`. Servicios: `app/services/firebase_auth.py`, `accounts.py`,
`athlete_duplicates.py`, `mailer.py` y `closing_emails.py`. Variables de entorno: `FIREBASE_PROJECT_ID`,
`BREVO_API_KEY`, `MAIL_FROM` y `ORGANIZER_EMAIL`. Las rutas son la propuesta para los carriles; lo de la cuenta va
bajo `/api/v1/account`, aparte de los routers del admin. Las reglas que el backlog no decía se confirmaron el
2026-12-09 (`DECISIONS.md`, «Reglas de la 0.13.0»).

#### Cuentas con Firebase

El frontend inicia sesión con Firebase y manda el ID token como `Authorization: Bearer`. La API lo verifica con las
claves públicas de Google (`securetoken@system.gserviceaccount.com`) y el id del proyecto (`FIREBASE_PROJECT_ID`), sin
cuenta de servicio (DECISIONS 2026-12-04).

El carril de cuentas cambia en `app/auth.py` `_user_of` e `is_admin_request`: con `is_firebase_token`
(`app/services/firebase_auth.py`) mandan un token `RS256` al verificador de Firebase en vez del de `HS256`. Un ID token
de Firebase nunca da acceso a un endpoint del admin ni de un rol del equipo: verificado, `403`; inválido, `401`.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /account` con un ID token válido de un uid que todavía no tiene cuenta | `200` con `id`, `email`, `name` y `is_active` (`true`): la cuenta se crea en ese request (primer login). La API no tiene registro propio: crear la cuenta con correo y contraseña es de Firebase. |
| 2 | El mismo uid otra vez, en cualquier endpoint de la cuenta | La misma cuenta; `email` y `name` se actualizan desde el token si cambiaron en Firebase. |
| 3 | Dos primeros requests a la vez del mismo uid | Una sola cuenta (`firebase_uid` único); ninguno da `5xx`. |
| 4 | Token vencido | `401` «El token venció; inicia sesión de nuevo», como hoy. |
| 5 | Firma que no es de una clave de Google, `alg` distinto de `RS256` (la lista de algoritmos es fija: nunca la del encabezado), `aud` distinto de `FIREBASE_PROJECT_ID`, `iss` distinto de `https://securetoken.google.com/<proyecto>`, `sub` vacío, `iat` o `auth_time` en el futuro (con el mismo margen de 30 s del login actual), o **falta** alguno de `exp`, `iat`, `aud`, `iss`, `sub` o `auth_time` | `401` «Token inválido». |
| 5b | `kid` que Google no publica (ni tras refrescar sus claves) | `401` «Token inválido». |
| 5c | No se pueden bajar las claves de Google (red, timeout, respuesta inválida) y no hay una en caché para ese `kid` | `503` «No se pudo verificar la sesión; intenta de nuevo». Nunca se acepta el token sin verificar la firma. |
| 6 | Sin `FIREBASE_PROJECT_ID` en el entorno | Un ID token de Firebase da `401` «Token inválido»; la app arranca igual y el login actual no cambia. Los tests usan un doble que firma tokens locales con los mismos claims; entra solo con `app.dependency_overrides` sobre la dependencia `get_signing_key` (por defecto, `google_signing_key`). Nada en `app/` importa `tests`. |
| 7 | ID token válido con `email_verified` falso, o sin `email` (cuenta sin correo cuenta como no verificada) | `403` «Verifica tu correo para continuar»; nunca `5xx`. |
| 8 | Cuenta desactivada (`is_active: false`) | `401` «Token inválido» en su próximo request, como un usuario del equipo desactivado. |
| 9 | `POST /auth/login` del admin y del equipo | Sin cambios. Sus tokens en `/account`: `403` «Esta acción es solo para cuentas». |
| 10 | ID token de Firebase en un endpoint del admin o de un rol del equipo | Verificado: `403` «No tienes permiso para esta acción» (token válido sin el rol; fila 12 de «Usuarios y roles»), sin acceso ni efecto. Inválido: `401`. |
| 11 | ID token de Firebase en una lectura de token opcional | Se responde como sin token. |
| 12 | Roles de una cuenta | Ninguno del equipo: la cuenta solo hace lo suyo; el equipo sigue con el login actual. |
| 13 | `GET /accounts` (admin), con `q` opcional | `200` con las cuentas (`id`, `email`, `name`, `is_active`) por correo; `q` busca en correo y nombre sin distinguir mayúsculas ni tildes. Sirve para elegir a quién vincular un atleta. |
| 14 | `PATCH /accounts/{id}` `{"is_active": false}` (admin) | `200`; desde su próximo request la cuenta da `401`. `true` la reactiva. No se borran cuentas. Inexistente `404`. |
| 15 | Privacidad | Ningún endpoint público devuelve el correo ni el nombre de una cuenta. |

#### Una cuenta maneja sus atletas

`GET` y `POST /account/athletes`, `GET` y `PATCH /account/athletes/{id}` y
`GET /account/athletes/{id}/eligible-categories`, con el mismo body y la misma respuesta que los de `/athletes`.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `POST /account/athletes` con los datos y un `club_id` de la lista | `201` con el atleta, su `account_id` (la cuenta) y `similar_athlete_ids` (ver «Duplicados sin CI»). |
| 2 | CI que ya tiene otro atleta (con cuenta o sin ella, incluso uno de la misma cuenta) | `409` «Ya existe un atleta con ese CI. Pídele al organizador que lo vincule a tu cuenta». No crea nada: nunca se vincula solo con el CI. |
| 3 | `GET /account/athletes` | Solo los atletas de la cuenta, por nombre, con CI, fecha de nacimiento y peso (son suyos). |
| 4 | `GET`, `PATCH` o `eligible-categories` de un atleta de otra cuenta o sin cuenta | `404` «Atleta no encontrado»: no revela que existe. |
| 5 | `PATCH /account/athletes/{id}` | La regla del `PATCH /athletes/{id}` de hoy: campos opcionales; CI repetido `409` con el mensaje de la fila 2; con inscripciones abiertas, si deja de encajar, `409` con las categorías y retiro con `confirm_withdrawal=true`; en un torneo en pesaje o en curso, `409` si deja de encajar; en uno finalizado no toca la inscripción. |
| 6 | Un cambio que lo saca de su categoría en un torneo en pesaje | `409` como en la fila 5: esa corrección la hace el admin («El admin corrige hasta iniciar»). |
| 7 | `GET /account/athletes/{id}/eligible-categories?tournament_id=` | Como el del admin, para sus atletas. |
| 8 | `PUT /athletes/{id}/account` `{"account_id": …}` (admin) | `200` con el atleta y su `account_id`. Atleta o cuenta inexistente `404`. Si ya tenía otra cuenta, pasa a la nueva. |
| 9 | `DELETE /athletes/{id}/account` (admin) | `200` con el atleta sin cuenta. Sus inscripciones no cambian. |
| 10 | Cuántas cuentas por atleta | A lo sumo una (`athletes.account_id`); una cuenta tiene cero o más atletas. |
| 11 | El admin con `/athletes` | Ve y edita todos, con cuenta o sin ella; `AthleteRead` suma `account_id` (nulo sin cuenta). |
| 12 | Borrar un atleta | No existe, ni para la cuenta ni para el admin (como hoy). |

#### Inscripción pública

`GET /account/registrations` (`tournament_id` opcional), `POST /account/registrations` (mismo body que
`POST /registrations`) y `DELETE /account/registrations/{id}`.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `POST` de un atleta suyo en una categoría donde encaja, con el torneo en `registration_open` | `201`: inscrito al enviar, sin aprobación. `registered_by_account_id` es la cuenta. |
| 2 | Las reglas de `POST /registrations` | Torneo no abierto `409` «Las inscripciones no están abiertas», no encaja `422`, ya inscrito en esa categoría o en otra del torneo `409`, en Festival nace `not_required`. Una sola regla para las dos rutas. |
| 3 | Atleta que no es suyo | `404` «Atleta no encontrado». Categoría inexistente `404`. |
| 4 | Dos `POST` a la vez del mismo atleta | Una sola inscripción: bloquea el torneo como `POST /registrations` (DECISIONS 2026-12-04). |
| 5 | `DELETE /account/registrations/{id}` de un atleta suyo con el torneo en `registration_open` | `204`, aunque lo haya inscrito el organizador. |
| 6 | `DELETE` con el torneo en pesaje o después | `409` «Las inscripciones no están abiertas»: desde ahí retira solo el admin. |
| 7 | `DELETE` de una inscripción de un atleta ajeno, o inexistente | `404` «Inscripción no encontrada». |
| 8 | `GET /account/registrations` | Las inscripciones de sus atletas, en el orden en que se hicieron, con la forma de `RegistrationRead` (pesos incluidos: son suyos). |
| 9 | El admin | Sigue inscribiendo con `POST /registrations` a cualquier atleta, con cuenta o sin ella; `registered_by_account_id` queda nulo. `RegistrationRead` suma `registered_by_account_id`. |
| 10 | Pagos | No se registran. |

#### El admin corrige hasta iniciar

Hoy, con el torneo en `weigh_in`: `PATCH /athletes/{id}` da `409` si el atleta deja de encajar en su categoría;
`POST` y `DELETE /registrations` exigen `registration_open` (`409`); no hay cambio de categoría. El pesaje
(`weigh-in`, `second-weigh-in`, `disqualify`, borrar el pesaje) ya funciona solo en `weigh_in`. Con este bloque, solo
el admin:

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `POST /registrations` con el torneo en `weigh_in` | `201` con las mismas reglas de encaje; nace `pending` (Festival `not_required`). |
| 2 | `DELETE /registrations/{id}` en `weigh_in` | `204`, con pesaje cargado o sin él. |
| 3 | `PATCH /registrations/{id}` `{"category_id": …}` en `registration_open` o `weigh_in` | `200`. Otra categoría del mismo torneo (`422` si no) donde el atleta encaje (`422`); la misma categoría no cambia nada. El pesaje vuelve a `pending` y se borran los pesos, o `not_required` si la nueva es Festival. Bloquea el torneo. |
| 4 | `PATCH /athletes/{id}` en `weigh_in` con un cambio que lo saca de su categoría | Como con inscripciones abiertas: `409` con las categorías afectadas y sin cambiar nada. Con `confirm_withdrawal=true`, ver 4b y 4c. |
| 4b | El mismo `PATCH` con `confirm_withdrawal=true` (en `registration_open` o `weigh_in`; la cuenta solo en `registration_open`) | La inscripción pasa sola a la categoría del mismo torneo donde ahora encaja, con el pesaje en `pending` y sin pesos (`not_required` si es Festival). La respuesta trae `moved_registrations` (`registration_id` y `category_id`). Decisión del usuario 2026-12-10: no hace falta retirar y volver a inscribir. |
| 4c | Lo mismo, pero no encaja en ninguna categoría del torneo | Se la retira (como hasta ahora) y la respuesta lo dice en `withdrawn_category_ids`. |
| 5 | `PATCH /athletes/{id}` en `weigh_in` que no lo saca de su categoría | `200`, como hoy. |
| 6 | Torneo `in_progress` o `finished` | Inscribir, retirar y cambiar de categoría: `409`. El `PATCH` del atleta sigue como hoy (`409` si deja de encajar en un torneo en curso; en uno finalizado se permite). |
| 7 | `draft` | Inscribir y cambiar de categoría `409`, como hoy. |
| 8 | La cuenta con el torneo en `weigh_in` | No inscribe ni retira (`409`); el `PATCH` de sus atletas sigue la regla de hoy (fila 5 de «Una cuenta maneja sus atletas»). |
| 9 | Un cambio del admin después de los correos de cierre | No manda otro correo: salen una sola vez por torneo. |
| 10 | `start` | Sortea con las inscripciones de ese momento; después todo queda congelado. |

#### Correo al vencer la fecha límite

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Vence la fecha límite (o el admin usa `close-registration`, que la pone en ahora) | El vigilante, dentro del minuto, arma los correos del torneo, los guarda en la bandeja y llena `closing_emails_queued_at`, todo en una transacción con el torneo bloqueado. Después los envía. |
| 2 | Cada cuenta con al menos un atleta suyo inscrito en el torneo | Un correo a su `email`: el torneo (nombre, fecha y lugar) y, por atleta, nombre, categoría (`name`) y modalidad. Sin CI, fecha de nacimiento ni peso. Se agrupa por la cuenta dueña del atleta, no por quién lo inscribió. |
| 2b | Atleta inscrito en combate y en poomsae (0.14.0) | Las dos inscripciones, cada una con su modalidad: «Combate» o «Poomsae». |
| 3 | Cuenta sin atletas inscritos en ese torneo | Sin correo. |
| 3b | Cuenta desactivada (`is_active` falso) con atletas inscritos | No recibe su correo; sus atletas sí van en la copia del organizador (fila 4). |
| 4 | Copia al organizador | Un solo correo a `ORGANIZER_EMAIL` con la lista de cada cuenta, también las desactivadas. Sin `ORGANIZER_EMAIL` no hay copia. Los atletas sin cuenta no van. |
| 5 | Una sola vez | Con `closing_emails_queued_at` lleno no se vuelve a armar: ni en la vuelta siguiente, ni con un request, ni tras un reinicio, ni con dos vueltas a la vez. |
| 6 | Con `BREVO_API_KEY` | Cada correo `pending` sale por la API de Brevo (`httpx`), con `MAIL_FROM` de remitente; si sale bien queda `sent` con `sent_at`. |
| 7 | Brevo falla (red, `4xx`, `5xx`) | Se registra en el log (sin la clave). `attempts` + 1 y `last_error`; se reintenta en la vuelta siguiente; con 5 intentos queda `failed` y no se reintenta. Un correo que falla no frena a los demás. Si Brevo no está disponible (sin red, `429` o `5xx`), solo ese correo suma el intento y la vuelta se corta: los demás siguen `pending` sin gastar intentos. Si Brevo rechaza la clave (`401`/`403`), el correo queda `held` con el error, sin gastar intentos, y la vuelta se corta; el admin lo reintenta con la fila 8b. |
| 8 | Sin `BREVO_API_KEY` | Los correos se guardan `held`: quedan en la bandeja sin enviarse. Si después se configura la clave no salen solos. |
| 8b | `POST /tournaments/{id}/outbox/retry` (admin) | `200` con la bandeja: los `held` y `failed` del torneo vuelven a `pending` con `attempts` en 0 y `last_error` nulo, y salen en la vuelta siguiente del vigilante. Sin `BREVO_API_KEY`: `409` «No hay clave de Brevo configurada». Los `sent` no cambian. Torneo inexistente `404`. |
| 9 | `GET /tournaments/{id}/outbox` (admin) | `200` con los correos del torneo por id: destinatario, asunto, cuerpo, estado, intentos, `sent_at`, `last_error`. Torneo inexistente `404`; sin el rol admin `403`. |
| 10 | El vigilante | Una tarea dentro del proceso (un worker, DECISIONS 2026-12-07) que revisa al arrancar y cada 60 s; sin cron. El error de una vuelta va al log y no la detiene. |
| 11 | El servicio estaba dormido al vencer la fecha | El primer request lo despierta, el vigilante arranca y revisa en ese momento. No hay disparo aparte por request. |
| 12 | Torneos ya vencidos al aplicar la migración | Quedan marcados: no se manda nada viejo. |
| 13 | Torneo sin inscripciones de cuentas | Se marca igual y no se encola nada. |
| 14 | Correos de Firebase (verificación, contraseña) | Los manda Firebase; no pasan por la bandeja. |
| 15 | Correo por cada inscripción | No existe. |

#### Duplicados sin CI

Parecido = mismo nombre normalizado (sin tildes, sin mayúsculas y sin espacios de más) y misma fecha de nacimiento
(DECISIONS 2026-12-04).

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `POST /athletes` o `POST /account/athletes` de un atleta parecido a otro | `201` igual (no bloquea), con `similar_athlete_ids`: los ids de los parecidos. |
| 2 | Sin parecidos | `similar_athlete_ids: []`. |
| 3 | Mismo nombre con otra fecha, o misma fecha con otro nombre | No es parecido. |
| 4 | Uno de los dos tiene CI | Se avisa igual; si los dos tienen CI (distintos) no es parecido. |
| 5 | `PATCH` que cambia el nombre o la fecha | También responde `similar_athlete_ids`, sin contarse a sí mismo. |
| 6 | La cuenta recibe ids de atletas que no puede ver | Sí: solo el id, que no le da acceso (`404`); el aviso le dice que hable con el organizador. |
| 7 | Qué hace el admin | Edita o vincula el atleta correcto; no hay fusión de atletas (YAGNI). |

#### Club de una lista

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /clubs` | Público, como hoy: es la lista para elegir. |
| 2 | La cuenta crea o edita un atleta con un `club_id` de la lista | `201` o `200`. |
| 3 | `club_id` inexistente | `404` «Club no encontrado», como hoy. |
| 4 | Un token de cuenta en `POST` o `PATCH /clubs` | `403`: los clubes los crea el admin. |
| 5 | Club escrito a mano | No existe: el body solo acepta `club_id`. |

## 0.14.0 — Poomsae y las dos modalidades

- [x] **Poomsae**:
  - Lo que ve Abel está en [`para-abel/poomsae.md`](para-abel/poomsae.md).
  - Categorías por grado, edad y género, sin peso.
  - Categorías sin llave: una lista con el puntaje de cada competidor (hasta 4 decimales), ordenada por puntaje.
  - Se carga solo el puntaje final: el sistema de pulsadores del club ya lo promedia entre jueces, con las 2 formas de
    los cinturones negros y la forma de desempate.
  - No hay empates: un puntaje igual a otro de la misma categoría se rechaza (422), y la mesa carga el que salió del
    desempate.
  - Un competidor solo en su categoría no es oro directo: necesita un puntaje mínimo para oro, plata o bronce. Los
    mínimos son por grupo de grado, editables en `draft` (cambian con el reglamento). Abajo del de bronce, sin
    medalla.
  - Las medallas suman al ranking de clubes con los mismos puntos que en combate.
  - Modelo de resultado propio; no se reusan `Match` ni `RoundScore`.
  - No entra a la cola de combates: la categoría entera se hace de una vez, en el área que le asigne el admin.
  - [x] Puntaje, corrección y clasificación (tablas «Puntaje», «Corregir» y «Clasificación»), con la guarda de `finish`.
  - [x] Medallas, podio, ranking de clubes y premiación (tablas «Medallas y podio», «Ranking de clubes» y «Premiación»), con los mínimos de medalla por grupo de grado.
  - [x] Ausente en poomsae (tabla «Ausente en poomsae»): «no se presentó» o «se retiró», que `finish` acepta en lugar del puntaje.
  - [Notion](https://app.notion.com/p/415fae3be03b81a9b769d4ac7a91532d)
- [x] **Inscribirse en kyorugi y en poomsae** del mismo torneo: la regla «un atleta, una categoría por torneo» pasa
      a ser por modalidad.

### Tablas de casos de la 0.14.0

Nombres del esqueleto: `Discipline.POOMSAE` (`poomsae`) y `Category.is_poomsae`; `PoomsaeScore` (`registration_id`
único, `score` con hasta 4 decimales, `recorded_by`, `recorded_at`); en cada grupo de grado `poomsae_min_gold`,
`poomsae_min_silver` y `poomsae_min_bronze` (nulos por defecto); el servicio `app/services/poomsae.py`. Las rutas son la
propuesta para los carriles. Las reglas que el backlog no decía se confirmaron el 2026-12-10 (`DECISIONS.md`).
**Competidor** de poomsae = una inscripción en una categoría de poomsae; **con puntaje** = tiene `PoomsaeScore`.

#### Categorías de poomsae

Un torneo nuevo nace con 242 categorías (212 de combate y 30 de poomsae). `GET /categories` tiene el filtro
`discipline`; el CHANGELOG y `docs/API.md` ya lo cuentan.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Torneo nuevo (Copa Diamante) | Además de las 212 de combate, una categoría de poomsae por grupo de grado × división de edad × género, con las mismas divisiones y grupos de la estructura (DECISIONS 2026-12-04): 3 × 5 × 2 = 30, con `discipline` `poomsae`. Siempre se generan, como las de combate. |
| 2 | Festival | Sin categoría de poomsae. |
| 3 | Campos de una categoría de poomsae | `min_weight`, `max_weight` nulos y `weight_label` «Todos los pesos»; edad (`age_label`, `min_age`, `max_age`) y grupo (`grade_group_id`, `grade_group_name`) como las de combate; `has_bracket` siempre `false`; `is_festival` `false`. |
| 4 | `name` | «Poomsae · Novatos · Cadete · Masculino»: con la modalidad y sin peso. El de las de combate no cambia. |
| 5 | `PUT /category-structure` en `draft` que agrega, quita o cambia un grupo o una división de edad | Las de poomsae se recalculan como las de combate: las que siguen correspondiendo se conservan con su `id`; las demás se crean o se borran. Cambiar solo los pesos no toca las de poomsae. |
| 6 | `PUT /category-structure?validate_only=true` | La vista previa (`categories`) incluye las de poomsae, cada una con su `discipline`. |
| 7 | `GET /categories?tournament_id=1&discipline=poomsae` | Solo las de poomsae; `discipline=sparring`, solo las de combate; sin el filtro, las dos modalidades. Un valor que no existe: `422`. |
| 8 | Torneos que ya existían al migrar | No tienen categorías de poomsae; en `draft`, el próximo `PUT` de la estructura las crea. |

#### Mínimos de medalla por grupo de grado

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /category-structure` | Cada grupo de grado trae `poomsae_min_gold`, `poomsae_min_silver` y `poomsae_min_bronze`; en un torneo nuevo, nulos (sin valores por defecto). |
| 2 | `PUT` en `draft` con un grupo `{"poomsae_min_gold": 7.5, "poomsae_min_silver": 7.0, "poomsae_min_bronze": 6.5}` | `200` y el `GET` los devuelve iguales. |
| 3 | `PUT` que no los envía | Quedan nulos: la estructura se reemplaza entera, como el resto de sus campos. |
| 4 | Un mínimo con más de 4 decimales, negativo o mayor que 10 | `422`; no cambia nada. |
| 5 | Oro menor que plata, plata menor que bronce, u oro menor que bronce (comparando solo los no nulos) | `422` con el nombre del grupo. Iguales se aceptan. |
| 6 | `PUT` fuera de `draft` | `409`, como hoy. |
| 7 | `validate_only=true` | Devuelve los mínimos enviados sin guardarlos. |

#### Inscripción en las dos modalidades

La regla vive en `register_athlete` (`app/services/registration_rules.py`), la misma para el admin y la cuenta.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Atleta inscrito en una categoría de combate; inscribirlo en una de poomsae del mismo torneo | `201`. |
| 2 | Inscribirlo en otra de combate del mismo torneo | `409` «El atleta ya está inscrito en otra categoría de combate de este torneo». |
| 3 | Inscrito en una de poomsae; inscribirlo en otra de poomsae del mismo torneo | `409` «El atleta ya está inscrito en otra categoría de poomsae de este torneo». |
| 4 | La misma categoría dos veces | `409` «El atleta ya está inscrito en esta categoría», como hoy. |
| 5 | Encaje en una de poomsae | Género, edad y grado, con `category_mismatch`; el peso no cuenta (la categoría no tiene `min_weight` ni `max_weight`). No encaja: `422`. |
| 6 | Inscripción nueva en una de poomsae | `weigh_in_status` `not_required`, como Festival: el pesaje no aplica. |
| 7 | Cargar un peso a una inscripción de poomsae | `409` «Esta inscripción no necesita pesaje» (el mismo texto pasa a valer para Festival). |
| 8 | `start` con inscripciones de poomsae | No pasan a `no_show` ni aparecen en `not_weighed_in`. |
| 9 | Atleta descalificado por peso en combate | Su inscripción de poomsae no cambia y compite. |
| 10 | `PATCH` del peso del atleta | No retira su inscripción de poomsae. Un cambio de grado, fecha de nacimiento o género que deja de encajar la retira, con la misma confirmación que en combate. |
| 11 | Cambiar la categoría de una inscripción (`PATCH /registrations/{id}`) a una de la otra modalidad | `422`: el cambio es dentro de la misma modalidad. A otra de la misma modalidad, como hoy. |
| 12 | Dos inscripciones a la vez del mismo atleta en dos categorías de poomsae (Postgres) | Queda una sola (bloqueo del torneo, como hoy); la otra `409`. |
| 13 | Migración | Ninguna restricción nueva en la base: los datos existentes (a lo sumo una inscripción por torneo) ya cumplen la regla. |

#### Puntaje de poomsae

`PUT /registrations/{id}/poomsae-score` `{"score": 7.835}` carga el puntaje, una vez: rol mesa de control o admin, solo
con el torneo `in_progress`. Bloquea el torneo antes de revisar.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Inscripción de poomsae, torneo en curso, `{"score": 7.835}` | `200` con `registration_id`, `score` 7.835, `recorded_by` (el usuario), `recorded_at` (UTC) y `corrections` vacía. |
| 2 | Hasta 4 decimales (`7.8350`, `8`, `0.0001`) | `200`. Con 5 o más (`7.83501`) o `NaN`/infinito: `422`. |
| 3 | Fuera de rango: menor que 0 o mayor que 10 | `422`. |
| 4 | Torneo antes de iniciar o `finished` | `409`. |
| 5 | Inscripción de una categoría de combate | `422` «La inscripción no es de poomsae». Inexistente: `404`. |
| 6 | Igual al de otro competidor de la misma categoría (7.835 y 7.8350 son iguales) | `422` «Otro competidor de la categoría ya tiene ese puntaje: cargá el del desempate»; no cambia nada. El mismo puntaje en otra categoría: `200`. |
| 7 | `PUT` sobre una inscripción que ya tiene puntaje | `409` «El competidor ya tiene puntaje: lo corrige el admin». Con el mismo puntaje (reintento): `200` con lo ya cargado, sin cambiar quién ni cuándo (2026-12-18). |
| 8 | Sin token | `401`. Rol inspector, pesaje o premiación: `403`. Token de una cuenta de Firebase: `403`. |
| 9 | Dos competidores de la misma categoría cargados a la vez con el mismo puntaje (Postgres) | Uno `200` y el otro `422`: el bloqueo del torneo los ordena. |

#### Corregir un puntaje de poomsae

Como corregir un combate (0.12.0): `POST /registrations/{id}/poomsae-score/corrections` `{"score": 7.9}` (o `null`)
reemplaza el puntaje; `GET /registrations/{id}/poomsae-score/corrections` lee la bitácora. Solo admin. Bloquea el
torneo antes de revisar.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Puntaje cargado hace 10 min, `{"score": 7.9}` | `200` con el puntaje nuevo. La bitácora suma una fila con `corrected_by`, `corrected_at` (UTC) y `previous_score`. `recorded_by` y `recorded_at` no cambian. |
| 2 | Pasaron más de `correction_window_minutes` desde `recorded_at` | `409` «Pasó el plazo para corregir este puntaje». El plazo corre desde la carga original, no desde la última corrección. |
| 3 | `{"score": null}` (lo cargado al competidor equivocado) | `204` sin cuerpo: queda sin puntaje y la bitácora guarda el anterior. La mesa lo puede volver a cargar con `PUT`, y el plazo corre desde esa carga nueva. |
| 4 | Inscripción sin puntaje | `409` (no hay puntaje que corregir). Inexistente: `404`. De combate: `422`. |
| 5 | Puntaje nuevo igual al de otro competidor de la categoría | `422`, como al cargar. Igual al que ya tenía: `200` (no es empate consigo mismo) y suma la fila. |
| 6 | Más de 4 decimales o fuera de 0 a 10 | `422`. |
| 7 | Torneo `finished` | `409`: `finish` cierra las correcciones. |
| 8 | Usuario sin rol `admin` | `403`; sin token `401`. |
| 9 | Dos correcciones seguidas | Dos filas en la bitácora, cada una con el valor de justo antes. |
| 10 | `GET .../corrections` | `200` con las correcciones por `corrected_at`, la más vieja primero; sin correcciones, vacía. La bitácora sigue aunque el puntaje se haya borrado con `null`. |
| 11 | Las medallas, el podio, el ranking y la premiación | Se recalculan solos (se calculan al leer). |

#### Clasificación

`GET /categories/{id}/poomsae-ranking`: lectura pública con la misma visibilidad que `GET /categories/{id}/registrants`.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Cuatro competidores: 7.9, 8.1, 7.5 y uno sin puntaje | `200`: 8.1 (`place` 1), 7.9 (2), 7.5 (3) y al final el sin puntaje, con `score` y `place` nulos. Los sin puntaje, por nombre. |
| 2 | Campos de cada fila | `registration_id`, `athlete_id`, `name`, `club_name`, `score`, `place`. Nunca CI, fecha de nacimiento ni peso. |
| 3 | Sin token: torneo en `draft` / antes del Pesaje | `404` / `403`, como `registrants` (`registrants_are_public`). Con token o desde el Pesaje, antes de iniciar: todos sin puntaje, por nombre. |
| 4 | Categoría de combate | `422` «La categoría no es de poomsae». Inexistente: `404`. |
| 5 | Se carga o corrige un puntaje | La lista se reordena al leer (no se guarda el orden). |

#### Medallas y podio

`category_medals` (`app/services/results.py`) devuelve las de poomsae con la misma forma; `list_podiums`, `club_ranking`
y la premiación parten de ahí. Las medallas y lugares se calculan con los puntajes cargados en ese momento: mientras la
mesa carga, son provisionales, como el ranking en vivo.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Tres o más con puntaje | Oro el 1.º, plata el 2.º y bronce el 3.º: un solo bronce, como en combate. |
| 2 | Dos con puntaje | Oro y plata, sin bronce. |
| 3 | Único inscrito de la categoría, con puntaje igual o mayor que `poomsae_min_gold` de su grupo | Oro. |
| 4 | Único inscrito, con puntaje entre `poomsae_min_silver` (incluido) y el de oro | Plata, sin oro. |
| 5 | Único inscrito, entre `poomsae_min_bronze` (incluido) y el de plata | Bronce, sin oro ni plata. |
| 6 | Único inscrito, por debajo del de bronce | Sin medalla. |
| 7 | Único inscrito y un mínimo nulo | Ese mínimo no exige nada: con los tres nulos, oro. |
| 8 | Único inscrito sin puntaje | Sin medalla. |
| 9 | Dos inscritos y solo uno con puntaje (el otro no se presentó) | Oro por orden, sin mínimo: «único» es único inscrito, como en combate. |
| 10 | `GET /tournaments/{id}/podiums` | Incluye las categorías de poomsae, en el orden de `GET /categories`, con `without_fight` siempre `false`. |
| 11 | `GET /tournaments/{id}/exhibition-candidates` | Nunca un competidor de poomsae. |

#### Ranking de clubes

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Oro, plata o bronce de poomsae | Suma `points_gold`, `points_silver` o `points_bronze` y cuenta en `gold`, `silver` o `bronze`, igual que en combate. |
| 2 | Único inscrito con oro por el mínimo | `points_gold` y `gold`, no `without_fight`: el mínimo ya exige mérito. |
| 3 | Único inscrito sin medalla | No suma. |
| 4 | Un atleta con medalla en combate y en poomsae | Suman las dos. |

#### Área

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `PUT /category-areas` con `category_ids` de poomsae | `200`: la categoría queda con ese `area_id` y la hace entera en esa área. |
| 2 | Selector `age_division_id` y/o `gender` | Incluye las de poomsae de esa división; el filtro opcional `discipline` lo acota a una modalidad. |
| 3 | `start` | Las de poomsae no tienen llave aunque tengan 2 o más inscritos, no entran a ninguna cola ni suman carga; sin área, siguen sin área (no se reparten). |
| 4 | Cambiar o borrar el área de una categoría de poomsae, en cualquier estado | Ninguna cola cambia; al borrar el área, la categoría queda sin área. |
| 5 | `finish` con una categoría de poomsae con competidores y alguno sin puntaje | `409` «Faltan puntajes de poomsae en: A, B» (los nombres de las categorías), como con combates por jugar. Con todos los puntajes, o una categoría sin inscritos: no lo impide. |

#### Pantalla pública, `/live` y «Mis combates»

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /live` y `/live/stream` | Sin poomsae: son la cola de combates. Cargar un puntaje no emite eventos. |
| 2 | «Mis combates» de un atleta o un club | Sin poomsae: son combates. La clasificación pública es la que muestra el puntaje. |

#### Premiación

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | `GET /tournaments/{id}/awards` | Una fila por competidor de poomsae, con las de combate, por categoría (orden de `GET /categories`). |
| 2 | Competidor con puntaje | `place_min` = `place_max` = el lugar de su medalla si la lleva (1 a 3 coinciden siempre con el podio); si no, su `place` de la clasificación. |
| 3 | Sin puntaje | Lugar nulo; marcar la entrega: `409`. |
| 4 | Único inscrito sin medalla por el mínimo | Lugar 1 y se puede marcar la entrega: qué recibe lo decide la persona con el lugar a la vista. Con plata o bronce por el mínimo: el lugar de su medalla (2 o 3). |
| 5 | `PUT` y `DELETE /registrations/{id}/award` | Igual que en combate. |
| 6 | Acta (`GET /categories/{id}/scoresheet`) de una de poomsae | `422`: el acta es de combates; la de poomsae no está en la 0.14.0. |

#### Ausente en poomsae

`PUT /registrations/{id}/poomsae-absence` `{"reason": "no_show"}` (o `"withdrawn"`) marca a un competidor como ausente:
«no se presentó» o «se retiró». `DELETE` lo devuelve a competir. Rol mesa de control o admin, solo con el torneo
`in_progress`. Bloquea el torneo antes de revisar, como el puntaje. La marca se guarda en la inscripción
(`poomsae_absence`, nula por defecto) y es excluyente con el puntaje.

| # | Situación | Resultado esperado |
|---|---|---|
| 1 | Inscripción de poomsae sin puntaje, torneo en curso, `{"reason": "no_show"}` | `200` con `registration_id` y `reason`. `GET /registrations` trae `poomsae_absence` (`no_show`, `withdrawn` o nulo) y la clasificación trae `absence`. Marcar otra vez con otro motivo cambia el motivo (`200`). |
| 2 | Competidor con puntaje cargado | `409` «El competidor ya tiene puntaje: el admin lo corrige a nulo primero». No cambia nada. |
| 3 | Cargar el puntaje (`PUT .../poomsae-score`) a un ausente | `409` «El competidor está marcado ausente: quitá la marca para cargarle puntaje». |
| 4 | `DELETE /registrations/{id}/poomsae-absence` | `204`: vuelve a competir (sin puntaje, se le puede cargar). Sin marca (reintento): también `204`, sin cambiar nada (2026-12-18). |
| 5 | Torneo fuera de `in_progress` (`PUT` y `DELETE`) | `409`. Inscripción de combate: `422` «La inscripción no es de poomsae». Inexistente: `404`. `reason` inválido o ausente: `422`. |
| 6 | `finish` | Pasa si cada competidor de poomsae tiene puntaje o marca de ausente. El `409` «Faltan puntajes de poomsae en: …» nombra solo las categorías con algún competidor sin puntaje y sin marca. |
| 7 | Clasificación, medallas y premiación | La clasificación pone a los ausentes al final (después de los que aún no tienen puntaje, por nombre), con `score` y `place` nulos y su `absence`. Sin medalla, sin lugar en la premiación (lugar nulo; marcar la entrega: `409`). El «único inscrito» de los mínimos no cambia: sigue contando inscritos, ausentes incluidos. |
| 8 | Permisos | Mesa de control y admin pueden; inspector, pesaje y premiación `403`; sin token `401`. Cada ruta está en `tests/permissions.py`. |
| 9 | Marcar ausente y cargar puntaje al mismo competidor a la vez (Postgres) | Una sola gana: nunca quedan las dos cosas. |

#### Reglas confirmadas el 2026-12-10

Lo que las tablas no podían deducir del backlog, `para-abel/poomsae.md` ni `DECISIONS.md`; el detalle, en
`DECISIONS.md` (2026-12-10, «Reglas de la 0.14.0»).

1. Las categorías de poomsae se generan siempre, con el filtro `discipline` en `GET /categories` (aviso a Kike: las 30
   nuevas aparecen en el listado).
2. Festival no tiene poomsae.
3. Los mínimos de medalla nacen nulos, y nulo = sin mínimo para esa medalla.
4. El puntaje va de 0 a 10.
5. Corregir un puntaje es como corregir un combate: solo el admin, dentro de `correction_window_minutes` desde la carga,
   con bitácora.
6. Medallas y lugares se calculan con los puntajes cargados: provisionales mientras se carga.
7. «Único» es único inscrito, como en combate.
8. El descalificado por peso en combate sigue en poomsae.
9. Filtro opcional `discipline` en la asignación de áreas.
10. `finish` exige a todos los competidores de poomsae puntaje o marca de ausente (`409`; decidido el 2026-12-16).
11. `/live`, el stream y «Mis combates» no muestran poomsae.

## Más adelante / sin versión

- [ ] **Foto de perfil** en Cloudflare R2: la base guarda la clave, se sube con una URL firmada, y la ven la cuenta
      y el admin. Salió de la 0.11.0: involucra menores y no hace falta para el ciclo.
      [Notion](https://app.notion.com/p/415fae3be03b81f9aca6fe1b1d8f62f8)
- [ ] Reglamento público en la vista de visitantes.
      [Notion](https://app.notion.com/p/415fae3be03b814682eec3c95ba1dd9b)
- [ ] Fotos del torneo (sin definir; involucra menores y consentimiento).
      [Notion](https://app.notion.com/p/415fae3be03b81a085b8d1443e8cbcfd)
- [ ] Adjuntar un PDF a la inscripción (el formulario del WordPress lo pide para Festival y poomsae). Se reevalúa
      con las cuentas.
- [ ] Endpoint que junte la página de detalle de categoría (categoría, inscritos y llave en un request), si el
      frontend externo lo pide.
- [ ] `POST /tournaments/{id}/start` más rápido, si molesta: `close_weigh_in` (`app/services/registrants.py`) carga
      atleta, club y categoría de a una inscripción (~1.000 consultas con 300 inscritos, unos segundos en Neon).
- [ ] Ideas del refinamiento del 2026-12-01, todavía sin pedido:
  - seeding por ranking;
  - bronce doble configurable (WT usa dos);
  - protestas;
  - check-in de llegada al gimnasio;
  - guardar quién pesó y cuándo;
  - duplicar un torneo;
  - exportar todo a CSV como respaldo ante un corte de internet.

## Preguntas abiertas para Abel

Las de los documentos de [`para-abel/`](para-abel/) las respondió el 2026-12-01 (audios) y ya están en cada versión.
Ninguna pendiente.

## Descartado

- **Inscripción por planilla Excel** (era la 0.9.0): Abel prefiere que cada uno se inscriba con su cuenta.
  [Notion](https://app.notion.com/p/415fae3be03b813eac58feed16593865)
- **Estatura mínima y máxima en la categoría** (era la 0.8.0): las categorías nunca se dividen por estatura.
- **Grados editables** (era la 0.8.0): los grados son fijos; lo editable son los grupos.
- **Plantillas de categorías editables con nombre** (era la 0.8.0): alcanza con la Copa Diamante fija, que cada
  torneo ajusta con el `PUT` de la estructura.
- **Fusionar categorías de peso contiguas** (Art. 6.1.1 de WT): la categoría de un solo inscrito queda campeón sin
  pelea.
- **Integración con el WordPress del club**: los dos sistemas quedan separados.
- **Editar un round suelto**: lo reemplaza «corregir un combate» con bitácora (0.12.0).
- **Acta en `.docx` generada por la API**: la API da los datos y el frontend imprime.
- **Link al sitio del club en la vista pública**: es configuración del frontend, no de la API.
- **Duración del combate por categoría** (refinamiento del 2026-12-01): una sola por torneo alcanza (YAGNI).
