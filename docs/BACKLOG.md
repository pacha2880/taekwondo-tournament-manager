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

- [ ] **Áreas de competición** (nombre y color), flexibles en cualquier estado del torneo: crear, editar y borrar.
  - Un torneo nuevo arranca con 2 áreas (Abel: según el campeonato hay 1 a 3; el club suele armar 2).
  - Borrar un área con combates pendientes pasa cada categoría entera al final del área con menos carga, en el
    mismo orden.
  - Un combate en curso impide borrarla (409).
- [ ] **Área de cada categoría**, la elige el admin (pedido de Abel: «infantiles en el área 1, mayores en el 2»,
      sin mover combates de a uno):
  - La categoría tiene un área. Se asigna de a muchas: por división de edad, por género o categorías sueltas.
  - Cambiar el área de una categoría con combates pendientes los pasa al final de la nueva área, en el mismo orden.
- [ ] **Reparto al iniciar**:
  - Cada categoría pelea entera en su área. Las que no tienen área se reparten solas, equilibrando la cantidad de
    combates entre áreas.
  - Dentro del área, los combates se ordenan por fase de la llave: los de la primera fase de todas sus categorías,
    después los de la siguiente, hasta las finales (no categoría por categoría).
  - Después el admin mueve combates entre áreas y reordena la cola. Reordenar reemplaza de una vez el orden de un
    área, con bloqueo.
- [ ] **Exhibición en la cola**: una llave de exhibición nueva va al final del área que indique el `POST`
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
- [ ] **Hora estimada** de cada combate, calculada al leer (no se guarda):
  - [x] La hora real de fin (`finished_at`) ya se guarda y se borra al deshacer un retiro; falta el cálculo.
  - Parte de la hora de inicio de los combates, un campo nuevo del torneo editable hasta iniciarlo, y suma la
    duración de los combates anteriores de su área.
  - La duración es una por torneo: 10 min por defecto, editable en `draft`. Los byes y walkovers duran 0.
  - Se guarda la hora real de fin de cada combate (al cargar su último round o su resultado). Lo que sigue en el área
    se recalcula desde ahí. No hay hora real de inicio, porque no hay botón «iniciar».
- [ ] **«Mis combates»**, público: los combates de un atleta y los de un club, con área, número, hora estimada, fase y
      resultado. Sin datos sensibles; los nombres van completos, como en el resto de lo público.
- [ ] La cola es solo de combates: poomsae no entra (la categoría entera se hace de una vez).
- [ ] **SSE que escale** (pedido de la sesión de la pantalla pública):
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
      día, o un ping).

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

- [ ] **Roles** con el login actual, sin Firebase. Los usuarios los crea el admin, y se guardan en una tabla de
      usuarios independiente de quién emite el token. Un usuario puede tener varios roles (por ejemplo, inspector y
      pesaje). Cada acción queda con el usuario que la hizo. [Notion](https://app.notion.com/p/415fae3be03b8164b7b5e59d660226c7)
  - **Mesa de control:** una por área (Abel). Llama a los atletas al área y carga rounds y retiros. El rol no se
    ata a un área: cualquier mesa de control opera cualquier área y el frontend filtra (YAGNI).
  - **Inspector:** la mesa de inspección, una sola para todas las áreas. Marca a los inspeccionados.
  - **Pesaje:** solo el pesaje.
  - **Premiación:** ve el lugar de cada competidor en cuanto queda eliminado (1, 2, 3, 4, 5–8…) y marca que ya
    recibió lo suyo (medalla o certificado; qué se entrega lo decide la persona). Podio y ranking no cambian.
  - El admin puede todo. Solo el admin crea torneos.
- [ ] **Corregir un combate ya cargado** (rounds o ganador), solo el admin, con bitácora (quién, cuándo y el valor
      anterior). Reemplaza a «editar un round».
  - Hasta 30 minutos después de cargado el resultado (Abel: es el plazo de los reclamos del jefe de Kwan). El plazo
    es un campo del torneo, 30 min por defecto, editable en `draft`. Pasado el plazo, 409.
  - Si cambia el ganador, la llave se corrige sola mientras el combate siguiente no se haya peleado; si ya se peleó,
    409.
- [ ] **Lesión o abandono en medio del combate** (hoy el retiro exige cero rounds): los rounds cargados quedan y gana
      el rival. Y **motivo de la victoria**, lo mínimo: puntos, retiro o descalificación.
- [ ] Datos para el acta imprimible: el frontend imprime; la API no genera `.docx`.
- Un round empatado sigue rechazándose (422): la mesa carga la diferencia (decisión del 2026-12-01).

## 0.13.0 — Cuentas e inscripción pública

El login actual convive con Firebase: lo siguen usando el admin y el equipo del evento (0.12.0); Firebase es para las
cuentas de instructores, padres y atletas. Sin cambio incompatible para el frontend. Lo que ve Abel está en
[`para-abel/cuentas-e-inscripcion.md`](para-abel/cuentas-e-inscripcion.md).

- [ ] **Cuentas con Firebase Auth** (crear cuenta con correo e iniciar sesión). La API verifica el token de
      Firebase. Los roles (admin, competidor y los de la 0.12.0) se guardan en nuestra base.
      [Notion](https://app.notion.com/p/415fae3be03b818d925eff564e07b1e8)
- [ ] **Una cuenta maneja uno o varios atletas**: el instructor de un club con todos sus alumnos (lo más común, según
      Abel), un padre con sus hijos o el propio atleta.
  - La cuenta crea y edita sus atletas con la misma regla que el admin (retiro confirmado de las categorías donde ya
    no encaja). Ve solo los suyos.
  - Si el CI ya existe, la API lo rechaza con un mensaje para pedírselo al organizador, y el admin vincula ese
    atleta a la cuenta. Nunca se reclama solo con el CI.
- [ ] **Inscripción pública**: con inscripciones abiertas, la cuenta elige entre las categorías en las que encaja el
      atleta (0.8.0). Queda inscrito al enviarla, sin aprobación. La cuenta retira a su atleta solo mientras sigan
      abiertas. El admin sigue inscribiendo a los atletas sin cuenta.
- [ ] **El admin corrige hasta iniciar**: después del cierre y durante el pesaje, el admin puede editar cualquier
      atleta (género, grado…), inscribir, retirar y cambiar de categoría, porque «siempre hay algún error». Al iniciar
      (sorteo) se congela. Revisar qué permite hoy en `weigh_in`.
- [ ] **Correo al cerrar inscripciones** con [Brevo](https://www.brevo.com) (300 por día gratis): cada cuenta recibe
      su lista de inscritos (atletas, categorías y modalidades) y el organizador una copia de cada lista. Sin correo
      por cada inscripción. Los correos de Firebase (verificación, contraseña) van aparte.
  - Sale en el momento en que vence la fecha límite, sin cron: un vigilante dentro del proceso revisa cada minuto
    los torneos vencidos sin enviar, y cualquier request a un torneo vencido también lo dispara (por si el servicio
    estaba dormido). Una sola vez por torneo.
  - Sin la clave de Brevo en el entorno, los correos quedan en una bandeja que ve el admin, sin enviarse.
- Pagos: no se registran (Abel: después del cierre, el instructor lo arregla con el organizador).
- [ ] **Club de una lista**: el competidor elige entre los clubes existentes; si el suyo falta, lo crea el admin.
- [ ] **Atletas duplicados sin CI**: el sistema avisa al cargar uno parecido, sin bloquear; el admin corrige los
      casos raros. El criterio de «parecido» se define acá.

## 0.14.0 — Poomsae y las dos modalidades

- [ ] **Poomsae**:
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
  - [Notion](https://app.notion.com/p/415fae3be03b81a9b769d4ac7a91532d)
- [ ] **Inscribirse en kyorugi y en poomsae** del mismo torneo: la regla «un atleta, una categoría por torneo» pasa
      a ser por modalidad.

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
