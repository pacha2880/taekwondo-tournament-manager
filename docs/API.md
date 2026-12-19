# Guía para consumir la API

La referencia exacta de cada endpoint y cada campo está en **`/docs`** (Swagger) o **`/redoc`** (más
cómoda para leer), y el contrato completo en **`/openapi.json`**, de donde se puede importar una
colección en Postman o Insomnia, o generar un cliente tipado. Esta guía cubre lo que ahí no se ve
de un vistazo: cómo recorrer los datos, cómo leer una llave, qué hacer con cada error y un flujo completo
de ejemplo.

- URL de desarrollo (para probar sin tocar datos reales): `https://taekwondo-tournament-manager-dev.onrender.com`
- URL de producción: `https://taekwondo-tournament-manager.onrender.com`
- En el plan gratis el servidor se duerme tras 15 minutos sin tráfico: **el primer request puede tardar
  30-50 segundos**. Conviene mostrar un estado de carga y no dar timeouts cortos.
- Mientras la versión sea `0.x` puede haber cambios incompatibles; cada uno se registra en el
  [`CHANGELOG`](../CHANGELOG.md). `GET /health` devuelve la versión desplegada.

## Acceso

Lecturas **públicas**: torneos, categorías, clubes, llaves, combates y la lista de inscritos de cada
categoría (nombre, club y estado del pesaje, nunca los kilos), salvo los torneos en preparación y los inscritos antes del Pesaje (ver «Qué se ve sin
token» en «Ciclo de vida de un torneo»). Todo `POST`, `PUT`, `PATCH` y `DELETE` y las
lecturas de **atletas e inscripciones** piden `Authorization: Bearer <token>` (esas respuestas
incluyen fecha de nacimiento y peso, y hay menores). El token se obtiene en
`POST /api/v1/auth/login` (formulario con `username` y `password`), dura 8 horas y no se renueva solo:
al recibir un `401`, hay que volver a iniciar sesión. La respuesta trae `roles` (el administrador del servidor, el
del `.env`, tiene `["admin"]`; los usuarios del equipo, los que les puso el admin): ver «Usuarios del equipo (0.12.0)».

**Desde un navegador (CORS):** un frontend en otro dominio solo puede leer las respuestas si su origen
está autorizado en el servidor (variable `CORS_ORIGINS`). Pasale al administrador del servidor el origen
exacto de tu frontend, por ejemplo `https://mi-frontend.example` o `http://localhost:5173` para
desarrollo. La API no usa cookies: el token viaja siempre en la cabecera.

## Recorrer los datos

Para una vista pública alcanza con tres llamadas sin token:

1. `GET /api/v1/tournaments` — la lista de torneos.
2. `GET /api/v1/categories?tournament_id={id}` — las categorías de un torneo. Cada una trae `name`, el nombre
   completo listo para mostrar (`Principiantes · Cadete · Masculino · 37.1–41 kg`); mostrá ese, no armes el nombre
   con las partes.
3. Según el campo `has_bracket` de la categoría:
   - `true`: `GET /api/v1/categories/{id}/bracket` — la llave.
   - `false`: `GET /api/v1/categories/{id}/registrants` — los inscritos, con nombre, club y estado del pesaje (`weigh_in_status`), ordenados por
     nombre. (La llave responde `404` mientras no se haya sorteado, y nunca la tienen Festival ni una categoría con un
     solo inscrito.) Antes del Pesaje (torneo en
     `registration_open`) la lista no es pública y responde `403`: en vez de pedirla, mostrar algo como «Lista
     disponible al cerrar las inscripciones».

Las listas no se paginan: devuelven todos los elementos. Sin filtro, las de categorías e inscripciones mezclan
todos los torneos, así que conviene pedirlas filtradas: `GET /categories?tournament_id=` y
`GET /registrations?tournament_id=` o `?category_id=` (con token). Más adelante el filtro va a ser obligatorio;
se avisará antes en el CHANGELOG.

`GET /categories` admite además `grade_group_id`, `gender` (`male` / `female`), `discipline` (`sparring` / `poomsae`; otro valor `422`) y `has_registrants`, todos opcionales y
combinables con `tournament_id`. Con `has_registrants=true` solo salen las categorías con al menos un inscrito (para no
mostrar las vacías); con `false`, las que no tienen ninguno. Sin token, `has_registrants` solo se acepta desde el
Pesaje (ver «Qué se ve sin token»).

## Estructura de categorías

Las categorías de un torneo salen de su **estructura** (no hay `POST /categories`), que se lee con
`GET /api/v1/tournaments/{id}/category-structure` (sin token):

- **Grupos de grado** (`grade_groups`): cada uno va de `from_grade` a `to_grade`. Entre todos cubren cada grado
  una sola vez, y el último siempre llega hasta `dan`.
- **Divisiones de edad** (`age_divisions`): cada una va de `from_age` a `to_age` (nulo en la última, sin tope). La
  edad se cuenta por año de nacimiento: año del torneo menos año de nacimiento.
- **Divisiones de peso** (`weight_limits` de cada edad, por género): límites superiores en kg. Con
  `[48, 55, 63, 73]` las divisiones son «Hasta 48 kg», «48.1–55 kg», «55.1–63 kg», «63.1–73 kg» y «Más de 73 kg».
  Si `has_weight_divisions` es `false` (Festival), hay una sola división, «Todos los pesos».
- **Pesos con un decimal como máximo**, en toda la API: los límites de la estructura y `weight_kg` del
  atleta. Con más decimales responde `422`: un atleta de 48.05 kg no cabría en
  «Hasta 48 kg» ni en «48.1–55 kg».

**Mínimos de medalla de poomsae (0.14.0, en construcción):** cada grupo de grado trae `poomsae_min_gold`,
`poomsae_min_silver` y `poomsae_min_bronze`, el puntaje (0 a 10, hasta 4 decimales) que necesita el único inscrito de
una categoría de poomsae del grupo para llevar esa medalla; por debajo del de bronce, no lleva. Nulo = sin mínimo. Se
envían en el `PUT` de la estructura (sin enviarlos quedan nulos) y no pueden ir de menor a mayor (oro ≥ plata ≥
bronce, `422`).

Cada combinación de grupo × género × edad × peso es una categoría, salvo **Festival**: la primera división de
edad, siempre presente y fija (hasta 9 años, contados por año de nacimiento: en un torneo de 2026 entra quien nació
en 2017 o después). Festival no tiene grupos de grado ni pesos: es una lista general por género, 2 categorías. Un
torneo nuevo nace con la estructura de la Copa Diamante (242 categorías: 212 de combate y 30 de poomsae).
Las de **poomsae** (`discipline: "poomsae"`) son una por grupo de grado × división de edad × género, sin Festival y
sin peso (`min_weight` y `max_weight` nulos, `weight_label` «Todos los pesos»); su `name` empieza con «Poomsae». Se
recalculan con la estructura igual que las de combate, y nunca tienen llave (`has_bracket` siempre `false`).
Cada categoría dice a qué grupo pertenece con `grade_group_id` y `grade_group_name` (por ejemplo `Novatos`), y
`name` incluye el grupo: sin él, dos categorías de la misma edad, género y peso se verían iguales. Ambos campos son
nulos en Festival.

Para cambiarla (con token y solo con el torneo en `draft`), `PUT /api/v1/tournaments/{id}/category-structure`
recibe la estructura completa sin Festival: los grupos con `id`, `name` y `from_grade`, y las divisiones con `id`,
`name`, `from_age` y `weight_limits`. Lo que trae `id` se conserva (y sus categorías también), lo que no trae `id`
se crea y lo que falta se borra; el último grupo no se puede quitar. Los nombres tienen hasta 60 caracteres,
`from_age` llega hasta 120 y cada lista de límites de peso tiene hasta 30. Si algo no es válido responde `422` con el
motivo y no cambia nada. Con `?validate_only=true` devuelve cómo quedaría (estructura y categorías) sin guardar:
sirve para una vista previa. Lo que el usuario todavía no guardó puede quedar en el navegador (por ejemplo en
`localStorage`), pero lo oficial es lo que devuelve el `GET`.

## Inscripciones

`POST /api/v1/registrations` responde `422` (con `detail` en español) si el atleta no encaja en la categoría: género
distinto; peso fuera de `min_weight`/`max_weight` (si los tiene); edad fuera de
`min_age`–`max_age` (edad = año del torneo menos año de nacimiento) o grado fuera del grupo de grado de la categoría.
Festival no tiene grupo ni pesos: solo revisa género y edad. Además: `409` si el torneo no está en `registration_open` o si
el atleta ya está inscrito en esa categoría o en otra de la misma modalidad del mismo torneo. Un atleta tiene a lo sumo una
inscripción de combate y una de poomsae por torneo. En poomsae el peso no cuenta y la inscripción nace `not_required`
(no se pesa; cargarle un peso da `409`); `PATCH /registrations/{id}` solo cambia dentro de la misma modalidad (`422`)
y corregir un atleta solo mueve su inscripción a una categoría de su misma modalidad.
Textos de los `409` que el frontend puede mostrar tal cual: «El atleta ya está inscrito en esta categoría», «El atleta ya
está inscrito en otra categoría de combate de este torneo», «El atleta ya está inscrito en otra categoría de poomsae de
este torneo» y, al cargar un peso a una inscripción que no se pesa, «Esta inscripción no necesita pesaje». El `422` de
`PATCH /registrations/{id}` entre modalidades dice «El cambio de categoría es dentro de la misma modalidad».

**El admin corrige hasta iniciar.** El admin inscribe (`POST`) y retira (`DELETE`) también con el torneo en `weigh_in`
(la inscripción nace `pending`, `not_required` en Festival; se retira con pesos cargados o sin ellos). `PATCH
/api/v1/registrations/{id}` con `{"category_id": …}` la pasa a otra categoría del mismo torneo (`422` si es de otro
torneo o el atleta no encaja ahí; `404` si no existe), en `registration_open` o `weigh_in`; el pesaje vuelve a `pending` y
se borran los pesos (`not_required` si la nueva es Festival), y con la misma categoría no cambia nada. Con el torneo en
preparación, en curso o finalizado, inscribir, retirar y cambiar de categoría dan `409`. Editar un atleta (`PATCH
/athletes/{id}`) con un cambio que lo saca de su categoría, en `registration_open` o `weigh_in`, responde `409` con las
categorías afectadas y, con `confirm_withdrawal=true`, la inscripción pasa sola a la categoría del mismo torneo donde
ahora encaja (pesaje `pending` sin pesos, `not_required` en Festival: `moved_registrations`) o, si no encaja en ninguna, se
retira (`withdrawn_category_ids`). Lo mismo vale con las inscripciones abiertas y para la cuenta. Las cuentas
inscriben y retiran solo con las inscripciones abiertas; su `PATCH` en `weigh_in` sigue dando `409` si el atleta deja de
encajar.

Para inscribir, listá los que encajan con `GET /api/v1/categories/{id}/eligible-athletes` (requiere token): devuelve
los atletas que cumplen esa regla, ordenados por nombre, e incluye a los ya inscritos; quiénes son lo da
`GET /registrations?category_id=`.

La consulta inversa es `GET /api/v1/athletes/{id}/eligible-categories?tournament_id=` (requiere token; `tournament_id`
es obligatorio): devuelve las categorías de ese torneo en las que encaja el atleta, ordenadas por id, sin mirar si ya
está inscrito ni el estado del torneo. Con la estructura de la Copa Diamante encaja en una de combate y en una de poomsae (una por modalidad). `404` si el atleta o el torneo no existen.

Cada inscripción trae `registered_by_account_id`: la cuenta que la hizo, o `null` si la hizo el organizador. Hasta que
lleguen las cuentas (0.13.0, en construcción) siempre es `null`.

## Cómo leer una llave

La llave trae **todos los combates de todas las rondas** en una lista plana (`matches`). Para dibujar el
árbol:

1. Agrupar por `round_number` (1 es la primera ronda; el número más alto es la final) y ordenar cada
   grupo por `slot` (0, 1, 2… de arriba hacia abajo).
2. El ganador de un combate avanza al combate cuyo id está en `next_match_id` (nulo en la final). El
   combate de `slot` par entrega su ganador al lado **rojo** (`athlete_red_*`) del siguiente, y el de
   `slot` impar al lado **azul**. Dicho de otra forma: el combate `i` de una ronda recibe a los
   ganadores de los combates `2i` y `2i + 1` de la ronda anterior.
3. `size` es la potencia de 2 igual o mayor al número de inscritos. Si sobran lugares, la primera ronda
   tiene **pases directos**: combates con `status: "bye"`, un solo lado ocupado (el otro es `null`) y
   `winner_id` ya definido. Ese ganador ya aparece colocado en el combate de la siguiente ronda, aunque
   nadie haya peleado todavía.
4. Un lado en `null` en una ronda posterior significa que ese atleta todavía no se conoce: espera el
   resultado de un combate anterior.
5. **Descalificados.** Quien quedó `disqualified` o `no_show` en el pesaje también está en la llave: el combate trae
   `athlete_red_disqualified` y `athlete_blue_disqualified` para marcarlo. Un descalificado no gana nada:
   - `walkover` (ganado sin pelear, W.O.): un lado está descalificado, su rival viene de un combate sin ganador, o el
     rival no se presentó (ver «Retiro» abajo). El otro gana (`winner_id` ya definido) y avanza, sin rounds.
   - `no_contest` (sin combate): los dos lados están descalificados. No hay ganador (`winner_id` nulo) y nadie avanza;
     el rival que lo esperaba en la ronda siguiente gana por `walkover`. Si todos los inscritos están descalificados,
     la final queda `no_contest` y la categoría sin ganador.
   - Un descalificado con pase directo queda como un `no_contest` con un solo lado ocupado.
6. `round_scores` trae el resultado de cada round cargado, en orden (1, 2, 3…). Al cargar un round se envía su
   `round_number`, que tiene que ser el siguiente; si no, la API responde `409` sin guardar nada. Así, reenviar un
   round cuya respuesta se perdió no lo guarda dos veces: al recibir ese `409`, volver a pedir el combate. Un combate pasa a `finished` cuando un atleta gana `rounds_to_win` rounds de la
   categoría (2 equivale a un combate al mejor de 3), o por un abandono o una descalificación con rounds cargados (ver
   «Retiro, abandono y descalificación de la mesa»). `win_method` dice por qué ganó: `points` (el round que decide el
   combate), `withdrawal` o `disqualification`; es `null` en un pase directo, un `walkover` automático y un `no_contest`. En un combate `bye`, `walkover` o `no_contest` no se cargan
   rounds: `409`.

Para mostrar nombres no hace falta pedir cada atleta: cada combate trae `athlete_red_name`,
`athlete_blue_name` y `winner_name`.

### Retiro, abandono y descalificación de la mesa

Si un atleta no se presenta, se lesiona o abandona en medio del combate, el admin llama a
`POST /api/v1/matches/{id}/forfeit` con `{"athlete_id": <el que se va>, "win_method": "withdrawal"}` (`win_method` es
opcional: `withdrawal` por defecto, o `disqualification` si lo descalifica la mesa; `points` es `422`). Solo con el torneo
`in_progress` y con el combate `pending` y con sus dos atletas definidos (puede tener rounds cargados): si no, `409`; si
el atleta no es uno de los dos lados, `422`. Sirve también en las llaves de exhibición. Responde el combate ya
actualizado, con `win_method`. Se guarda quién lo registró (`result_recorded_by`), pero la API no lo devuelve.

- **Con rounds cargados** (abandono o lesión en medio del combate) los rounds quedan y el combate pasa a `finished`, no a
  `walkover` (que es «ganado sin pelear»): quien se fue perdió peleando, y puede llevar plata o bronce con la regla de
  siempre. `forfeited_athlete_id` dice quién se fue: por eso aparece en un `walkover` por retiro y en un `finished` por abandono con rounds.
- **La descalificación de la mesa** solo hace perder ese combate: no cambia la inscripción ni el pesaje del atleta.

- **Sin rounds**, en la llave el combate pasa a `walkover` (el mismo estado de un W.O. automático, no hay uno nuevo): `winner_id` es
  el otro atleta, que avanza a la siguiente ronda como siempre, y `forfeited_athlete_id` es el que no se presentó. En un
  `walkover` automático (rival descalificado o sin rival) `forfeited_athlete_id` es `null`: así se distinguen y se
  puede dibujar al ausente. Si el ganador queda frente a un combate `no_contest`, el siguiente también se resuelve por
  `walkover` (automático).
- **Deshacer**: `DELETE /api/v1/matches/{id}/forfeit` devuelve el combate a `pending`, sin ganador ni `win_method` (con
  los rounds que tenía), y vacía su lugar en el combate siguiente. Solo con el torneo `in_progress`, si el combate tiene
  `forfeited_athlete_id` (`409` «Este combate no tiene un retiro para deshacer»; un W.O. automático no se deshace, ni un combate cuyos rounds ya le dan `rounds_to_win` a un lado, que pasa tras una corrección por retiro con el ganador ganando por puntos) y si el combate siguiente
  sigue `pending` y sin rounds (`409` si el ganador ya avanzó y peleó, o si el siguiente se resolvió solo: por ejemplo,
  un `walkover` en cascada porque el otro lado era `no_contest`; ese caso no se puede deshacer por la API).
- **Medallas** (ver Podios): quien se retira en la final conserva la plata; quien se retira en una semifinal lleva
  bronce solo si nadie perdió peleando una semifinal, o la plata si se retiró ante el campeón y la final fue un
  walkover automático; quien se retira antes de la semifinal no lleva medalla. Un campeón que ganó por retiro de su
  rival no es «sin pelea».

### Fases del combate e inspección

`MatchRead` trae `phase`, `red_inspected` y `blue_inspected`, aparte de `status`. La fase dice dónde va el combate en el
día del evento: `pending` (en la cola), `called` (llamado a la mesa de inspección, una sola para todas las áreas) y
`ready` (los dos lados inspeccionados; se cumple solo, nadie lo marca). «En combate» no es una fase: es `status`
`pending` con rounds cargados (el primer round lo marca; no hay botón «iniciar»), y la `phase` no cambia al cargarlo.
Para no deducirlo, cada combate trae `in_combat` (`true` justo en ese caso).
En un combate terminado (`status` distinto de `pending`) `phase` es `null`; si se deshace un retiro, vuelve a leerse la
fase que tenía. Un round se carga aunque el combate no haya sido llamado.

- `POST /api/v1/matches/{id}/call` llama al combate (`pending` → `called`). Se pueden llamar varios a la vez, de
  cualquier área. `409` si el torneo no está `in_progress`, si ya fue llamado, tiene rounds o terminó, o si le falta un
  atleta.
- `PUT /api/v1/matches/{id}/inspection` con `{"red_inspected": bool, "blue_inspected": bool}` (lo que no se envía no
  cambia). Con los dos lados marcados la fase pasa a `ready`; si se desmarca uno, vuelve a `called`. `409` si el combate
  no fue llamado, tiene rounds o terminó.
- `DELETE /api/v1/matches/{id}/call` deshace el llamado: vuelve a `pending` y las dos marcas a `false`. `409` si no fue
  llamado, tiene rounds o terminó.

Todos piden token y devuelven el combate ya actualizado. Quien pasó el pesaje y no se presenta al llamado se registra con
el retiro de arriba.

`finished_at` es la hora real de fin (UTC): se guarda al cargar el round que decide el combate y al registrar un retiro, y
vuelve a `null` al deshacer el retiro. Los pases directos, los `walkover` automáticos y los `no_contest` no la tienen.

## Podios

`GET /api/v1/tournaments/{id}/podiums` es público (sin token) desde que el torneo está `in_progress`; antes responde
`409` (y `404` en `draft`). Devuelve una entrada por categoría que no es Festival (también las que no tienen inscritos, con todo `null`), en el
orden de `GET /categories`. Cada entrada trae `category_id`, `category_name`, `gold`, `silver` y `bronze` (`id`, `name`,
`club_id`, `club_name` del atleta, o `null` mientras no se define) y `without_fight`. Festival no entra al podio (en el
evento todos llevan medalla de oro); cada niño suma `points_festival` al ranking.

- **Con llave**: el podio se define al terminar la final; antes, todo `null`. Vocabulario: «descalificado» es
  `disqualified` o `no_show` del pesaje; «retiro» es un combate `walkover` con `forfeited_athlete_id` (pasó el pesaje
  pero no se presentó); «walkover automático» es el que no tiene `forfeited_athlete_id` (rival descalificado o sin
  rival); «perdió peleando» es ser el lado perdedor de un combate `finished`. Oro, el ganador de la final (`finished` o
  `walkover`). Si la final es `no_contest` o no terminó, no hay medallas.
- **Plata**: si la final se peleó, quien la perdió; si fue por **retiro**, el finalista que se retiró (llegó a la
  final, así que conserva la plata); si fue un walkover automático (no llegó rival), quien perdió con el
  campeón en su semifinal (peleando o porque se retiró), o `null` si no hubo. En una llave de 2 no hay semifinal: la plata es el otro finalista si
  hubo final peleada o retiro, y `null` si el rival estaba descalificado.
- **Un solo bronce** (llaves de 4 o más): quien perdió peleando con el campeón en su semifinal, si no es ya la plata; si
  no (pase directo, rival descalificado o retiro en esa semifinal), quien perdió peleando la otra semifinal, si no es la
  plata; si tampoco hubo, `null`. No hay combate por el bronce. Quien se retira en una semifinal lleva el bronce solo si nadie perdió peleando una semifinal (por ejemplo, llave de 3 con bye del campeón).
- **Nunca llevan medalla** los descalificados ni quien se retiró antes de la semifinal (por ejemplo, en cuartos), aunque el
  bronce quede vacío. Quien se retira en una semifinal o en la final sí puede llevarla, como dicen las líneas de arriba.
- **Sin llave** (un solo inscrito): si está habilitado, es oro; si está descalificado, todo `null`.
- **Poomsae** (0.14.0): una entrada por categoría de poomsae, sin llave. Con los puntajes cargados en ese momento: oro, plata
  y un solo bronce para los puntajes 1.º, 2.º y 3.º de `GET /categories/{id}/poomsae-ranking`. Con un solo inscrito, la
  medalla que alcanza su puntaje según los mínimos de su grupo de grado: oro desde `poomsae_min_gold`, plata desde
  `poomsae_min_silver`, bronce desde `poomsae_min_bronze`, ninguna por debajo; un mínimo nulo no exige nada (con los tres
  nulos, oro). Sin puntaje, sin medalla. Con dos o más inscritos no hay mínimos: aunque solo uno tenga puntaje, es oro.
  `without_fight` es siempre `false`. Son provisionales mientras la mesa carga puntajes.
- `without_fight` es `true` si el oro es (a) el único inscrito habilitado de una categoría sin llave, o (b) el campeón
  de una llave que no peleó ningún combate `finished` y no ganó ninguno por retiro: todas sus victorias fueron pases
  directos o walkovers automáticos. Si su rival se retiró en la pelea, **no** es «sin pelea». Es lo que define quién es
  candidato a exhibición.

## Ranking de clubes

`GET /api/v1/tournaments/{id}/ranking` es público (sin token) desde que el torneo está `in_progress`; antes responde
`409` (y `404` en `draft`), igual que los podios. Se calcula al pedirlo, así que va creciendo con el torneo y al
finalizar queda el definitivo. Devuelve una entrada por club con algún punto, medalla o niño de Festival: `club_id`, `club_name`,
`points` y las cantidades `gold`, `silver`, `bronze`, `without_fight` y `festival`. Orden: `points`, después `gold`,
`silver`, `bronze` y nombre del club.

- Cada oro, plata y bronce de los podios suma los puntos de su medalla al club del atleta. El campeón de una llave suma
  `points_gold` y cuenta como oro aunque su podio tenga `without_fight` verdadero (por descalificados): los puntos son
  los normales. Solo el único inscrito de una categoría sin llave suma `points_without_fight` y cuenta en
  `without_fight`, no como oro. Cada niño inscrito en una categoría Festival suma `points_festival` a su club. Las
  medallas que todavía no se definen no suman; sin campeón, nadie suma.
- **Puntos del torneo**: `points_gold` (7), `points_silver` (3), `points_bronze` (1), `points_without_fight` (1) y
  `points_festival` (7) vienen en todo `Tournament`. Las medallas de poomsae (0.14.0) suman con los mismos puntos y cuentan
  en `gold`, `silver` y `bronze`, también la del único inscrito (el mínimo ya exige mérito); nunca en `without_fight`.
  Un atleta con medalla en combate y en poomsae suma las dos. `points_gold`, `points_silver` y `points_bronze` se leen del torneo. Se cambian con `PATCH /tournaments/{id}` (enteros de 0 a 1000, nunca
  `null`) y solo con el torneo en `draft`: en otro estado responde `409`. No se piden al crear el torneo.

## Exhibición

Llaves de exhibición: combates entre **campeones sin pelea** (ver Podios) para que también compitan. Son una llave
como las demás (`BracketRead`, mismos combates y `next_match_id`), pero con `category_id` nulo, un `name` y el
`tournament_id` al que pertenecen (las llaves de categoría ahora también traen `tournament_id`; su `name` es nulo). Se
gana con **2 rounds**. No suman al podio ni al ranking. Los combates se juegan con `POST /matches/{id}/rounds` y se leen
con `GET /matches/{id}`, como siempre.

- `GET /tournaments/{id}/exhibition-candidates` (token): los campeones sin pelea, con `id`, `name`, `club_id`,
  `club_name`, `category_id`, `category_name` y `exhibition_brackets` (en cuántas llaves de exhibición del torneo está).
  Festival nunca. Un atleta campeón sin pelea en dos categorías aparece dos veces. `409` antes de que empiece el torneo.
  Es candidato quien tiene `without_fight` verdadero en el podio: el único inscrito sin llave, o el campeón de una
  llave por descalificados (aunque ya sumó como oro). Quien ganó por el retiro de su rival no lo es.
- `POST /tournaments/{id}/exhibition-brackets` (token): `athlete_ids` (2 o más, sin repetir; `422` si no) y `name`
  opcional (1 a 60 caracteres; por defecto «Exhibición N»). Responde `201` con la llave, sorteada separando clubes y con
  pases directos. `422` con los nombres de quienes no son candidatos. Solo con el torneo `in_progress` (`409`). Un atleta
  puede estar en varias llaves.
- `GET /tournaments/{id}/exhibition-brackets` y `GET /exhibition-brackets/{id}`: públicos (en `draft`, `404` sin token).
  `404` si el id es de una llave de categoría.
- `DELETE /exhibition-brackets/{id}` (token): `204`, solo con el torneo `in_progress` y sin ningún round cargado
  (`409`: «La llave ya tiene rounds cargados: no se puede borrar»).
- `POST /tournaments/{id}/finish` también exige las llaves de exhibición terminadas (`409` con su `name`).

## Día del evento (0.11.0, en construcción)

Áreas de competición, la cola de combates de cada una, la mesa de inspección y la hora estimada. Ya están las áreas, la
cola y su reparto (más abajo); la inspección, la hora estimada y la pantalla en vivo llegan en los próximos PRs de la
0.11.0 (grupo «Pantalla en vivo»).

- Todo torneo nace con **2 áreas**: «Área 1» (`#1E88E5`) y «Área 2» (`#43A047`). Los torneos que ya existían sin
  iniciar (`draft`, `registration_open`, `weigh_in`) también las tienen; los ya iniciados, no.
- **Hora estimada:** el torneo suma `matches_start_at` (hora de inicio de los combates; nula por defecto) y
  `match_duration_minutes` (10 por defecto). `matches_start_at` se envía con `PATCH` en ISO 8601 **con zona horaria**
  (sin zona, `422`) y se devuelve en UTC, como la fecha límite; se cambia hasta iniciar el torneo (`draft`,
  `registration_open`, `weigh_in`; después `409`) y `null` la borra. `match_duration_minutes` va de 1 a 60 (`422`) y
  solo se cambia en `draft` (`409`).
- Las categorías suman `area_id` (nulo mientras no se asigna).
- Los combates suman `area_id` y `queue_position` (área y número en su cola; nulos fuera de la cola), `phase`
  (`pending`, `called` o `ready`; aparte de `status`, que no cambia; `null` en un combate terminado), `red_inspected`, `blue_inspected` y
  `finished_at` (hora real de fin, en UTC). «En combate» es `status` `pending` con algún round; no es una fase (lo
  dice `in_combat`).

**Áreas** (se pueden crear, editar y borrar en cualquier estado del torneo):

- `GET /tournaments/{id}/areas` (público; en `draft` sin token, `404`): `id`, `tournament_id`, `name`, `color`, por `id`.
- `POST /tournaments/{id}/areas` `{"name", "color"}` (`201`) y `PATCH /areas/{id}`: el nombre es único en el torneo
  (`409`), hasta 60 caracteres, y el color es `#RRGGBB` (`422`).
- `DELETE /areas/{id}` (`204`): cada categoría (o llave de exhibición) con combates pendientes en el área pasa entera, en
  el mismo orden, al final del área con menos combates pendientes (empate: la de menor `id`); un combate llamado o listo
  conserva su fase y sus marcas. Los terminados quedan sin área. `409` si es la única área o si tiene un combate en
  combate (con rounds y sin terminar).
- `PUT /tournaments/{id}/category-areas` `{"area_id": 3 | null, ...selector}`: el selector es `category_ids`, o
  `age_division_id`, `gender` y/o `discipline` (`sparring` o `poomsae`; se combinan con «y»). Las categorías de poomsae
  se asignan a un área entera, pero nunca entran a la cola de combates. Sin selector, o `category_ids` con un filtro, `422`; un id
  inexistente o de otro torneo, `422`. Responde con las categorías que cambiaron. Con el torneo en curso, los combates
  pendientes de esas categorías pasan al final de la cola de la nueva área, en el mismo orden (los que están en combate
  o terminados se quedan). `null` deja a las categorías sin área.

**Cola** (la arma `POST /tournaments/{id}/start`): cada categoría pelea entera en su área; las que no tienen área se
reparten solas, de la que más combates tiene a la que menos, cada una al área con menos carga. Dentro del área, los
combates van por fase de la llave: los de la primera ronda de todas sus categorías, después los de la siguiente, hasta
las finales. Entran todos los combates `pending`, también los de rondas posteriores con un lado por definir; los pases
directos y los que ya nacen terminados no.

- `GET /areas/{id}/queue` (público; en `draft` sin token, `404`): todos los combates del área, los terminados también,
  por `queue_position` (1..n sin huecos).
- `POST /matches/{id}/move` `{"area_id"}`: pasa un combate pendiente (sin rounds) al final de la cola del área
  destino; conserva fase e inspección. No se elige la posición: para eso, reordenar. `409` si está en combate,
  terminó o no está en la cola; `422` si el área no existe o es de otro torneo.
- `PUT /areas/{id}/queue` `{"match_ids": [...]}`: reemplaza el orden de los pendientes del área. `match_ids` tiene
  que ser exactamente los pendientes (`422` si falta uno, sobra uno, hay uno repetido o de otra área). Los que no son
  pendientes conservan su número. Responde con la cola nueva.
- Mover y reordenar solo con el torneo en curso (`409`).

## Mesa, roles y correcciones (0.12.0, en construcción)

Ya están los usuarios del equipo, la premiación, las correcciones, el abandono y el motivo de la victoria.

### Usuarios del equipo (0.12.0)

El admin crea los usuarios de la mesa de control, inspección, pesaje y premiación. Son del sistema, no de un torneo.
Roles (`TeamRole`): `admin`, `control_table`, `inspector`, `weigh_in`, `awards`; un usuario puede tener varios.

- `POST /api/v1/team-users` `{"username": "mesa1", "password": "…", "roles": ["control_table"]}` (token de admin) →
  `201` con `id`, `username`, `roles`, `is_active`. Nunca devuelve la contraseña ni su hash. `409` si el `username` ya
  existe o es el del admin del `.env`; `422` si `roles` está vacío, repite o trae un valor desconocido, la contraseña
  tiene menos de 8 caracteres o el `username` va vacío o pasa de 60.
- `GET /api/v1/team-users` lista a todos (también los desactivados). `PATCH /api/v1/team-users/{id}` cambia
  `password`, `roles` (reemplaza la lista entera) o `is_active`; lo que no se envía no cambia (`404` si no existe).
  No se borran usuarios: se desactivan.
- **Login**: el mismo `POST /api/v1/auth/login` (formulario) de siempre. Responde `access_token`, `expires_in` y
  `roles`. Contraseña equivocada, usuario inexistente o desactivado dan el mismo `401` «Usuario o contraseña
  incorrectos». El token también lleva `roles` como información, pero no decide nada: los roles y `is_active` se leen
  de la base en cada request, así que un cambio vale desde el siguiente (un usuario desactivado recibe `401` con su
  token todavía vigente).
- Cambiar `ADMIN_USERNAME` a un nombre que ya tiene un usuario del equipo es un error de configuración: ese nombre
  solo entra con la contraseña del `.env`. El `username` no distingue mayúsculas al crearlo (`Mesa1` choca con `mesa1`);
  para iniciar sesión sí.
- `GET /api/v1/auth/me` (cualquier token) → `{"username", "roles"}`: sirve al frontend para saber qué pantallas mostrar.
- Un token válido sin el rol que pide un endpoint recibe `403` «No tienes permiso para esta acción»; sin token o con
  uno inválido, `401`. Las lecturas de token opcional responden como sin token si el rol no es `admin`.

### Qué puede cada rol (0.12.0)

El admin (el del `.env` o un usuario con `admin`) puede todo. Con varios roles vale la unión. Lo que no está en la tabla
es solo del admin: clubes, atletas, `eligible-*`, crear y editar torneos y su ciclo de vida, `category-structure`,
inscripciones (`POST` y `DELETE`), exhibición, áreas, mover y reordenar combates, correcciones y `/team-users`. Las
lecturas públicas (torneos, categorías, llaves, combates, inscritos, podios, ranking, áreas, colas, `/live`, «Mis
combates») no cambian.

| Endpoint | Mesa de control | Inspector | Pesaje | Premiación |
|---|---|---|---|---|
| `POST` y `DELETE /matches/{id}/call` | sí | | | |
| `POST /matches/{id}/rounds`, `POST` y `DELETE /matches/{id}/forfeit` | sí | | | |
| `PUT /registrations/{id}/poomsae-score` | sí | | | |
| `PUT` y `DELETE /registrations/{id}/poomsae-absence` | sí | | | |
| `PUT /matches/{id}/inspection` | | sí | | |
| `GET /registrations` | | | sí | |
| `POST` y `DELETE /registrations/{id}/weigh-in`, `POST /registrations/{id}/second-weigh-in` y `/disqualify` | | | sí | |
| `GET /tournaments/{id}/awards`, `PUT` y `DELETE /registrations/{id}/award` | | | | sí |
| `GET /categories/{id}/scoresheet` | sí | | | sí |

Se guarda el usuario que cargó cada round, retiro, abandono o descalificación, corrección y entrega de premiación; el
pesaje, el llamado y la inspección no guardan quién.

### Correcciones, abandono y motivo de la victoria (0.12.0)
- El torneo suma `correction_window_minutes` (30 por defecto): los minutos que tendrá el admin para corregir un combate
  desde que se cargó su resultado.
- Los combates suman `win_method`, el motivo de la victoria: `points`, `withdrawal` (el rival no se presentó, se
  lesionó o abandonó) o `disqualification`. Es `null` mientras no termina y en pases directos, `walkover` automáticos
  y `no_contest`. El round que decide el combate lo deja en `points`; `forfeit`, en `withdrawal` o `disqualification`.
- **Corregir un combate ya cargado** (solo admin): `POST /matches/{id}/corrections` con el resultado nuevo y completo,
  `{"round_scores": [{"red_points": 8, "blue_points": 5}, ...], "win_method": "points", "winner_id": null}`. Responde el
  combate. Con `points` (por defecto) el ganador sale de los rounds: ninguno empata, el último es el que le da
  `rounds_to_win` a un lado y no antes, y un `winner_id` distinto al que sale es `422`. Con `withdrawal` o
  `disqualification`, `winner_id` es obligatorio (uno de los dos lados), los rounds pueden ser menos o ninguno
  (`walkover`, sin rounds; `finished`, con ellos), y `422` si los rounds ya le dan `rounds_to_win` al otro lado.
  - Se corrige un `finished` o un `walkover` con `forfeited_athlete_id`; un pase directo, un `walkover` automático, un
    `no_contest` o un `pending` dan `409`.
  - Solo con el torneo `in_progress` (`finish` cierra las correcciones) y hasta `correction_window_minutes` después de
    `finished_at` (`409` «Pasó el plazo para corregir este combate»; también si no tiene `finished_at`). `finished_at` no
    cambia con la corrección: el plazo corre desde el resultado original.
  - Si cambia el ganador, el nuevo ocupa su lugar en el combate siguiente (con la inspección de ese lado en `false`)
    mientras ese combate siga `pending` y sin rounds; si ya se peleó (o se resolvió por `walkover`), `409` y no cambia
    nada. El podio y el ranking se recalculan solos.
  - Un combate de una llave de exhibición se corrige igual.
- `GET /matches/{id}/corrections` (solo admin): la bitácora, de la más vieja a la más nueva. Cada fila trae
  `corrected_by`, `corrected_at` (UTC) y `previous`, el resultado de justo antes (`status`, `winner_id`, `win_method`,
  `forfeited_athlete_id` y `round_scores`).
- `PATCH /tournaments/{id}` acepta `correction_window_minutes` (de 1 a 240; solo en `draft`, `409` después).
- Quién cargó cada cosa: cada round guarda `recorded_by`; el retiro, abandono o descalificación, `result_recorded_by`. Ninguno se devuelve todavía en las respuestas públicas.

### Premiación y acta (0.12.0)

Todo con token (premiación y admin; el acta también la mesa de control) y con el torneo `in_progress` o `finished`
(`409` antes).

- `GET /tournaments/{id}/awards`: una fila por inscripción de cada categoría, por categoría (como `GET /categories`) y
  lugar (los que no tienen lugar, al final): `registration_id`, `athlete_id`, `athlete_name`, `club_name`,
  `category_id`, `category_name`, `place_min`, `place_max`, `award_delivered`, `award_delivered_at` (UTC) y
  `award_delivered_by`. Sin CI, fecha de nacimiento ni peso.
- El lugar se conoce en cuanto el competidor queda eliminado. En una llave de R rondas, quien pierde en la ronda r
  antes de semifinales queda `2^(R-r)+1`–`2^(R-r+1)` (en una llave de 8, la ronda 1 es 5–8; en una de 16, 9–16). Quien
  perdió una semifinal es 3–4 hasta que se define la final; después, 3 el bronce del podio y 4 el otro. Oro y plata son
  1 y 2: los lugares 1 a 3 son siempre los de `GET /podiums`, que no cambia. Quien no se presentó lleva el lugar de la
  ronda donde quedó eliminado. El único inscrito de una categoría sin llave es 1 desde que se inicia el torneo.
- `place_min` y `place_max` son nulos mientras sigue compitiendo, si quedó descalificado en el pesaje (`disqualified`,
  `no_show`) y en Festival. Las llaves de exhibición no aparecen.
- `PUT /registrations/{id}/award` marca que recibió lo suyo (medalla o certificado; qué se entrega no se guarda) y
  responde con su fila; repetirlo no cambia nada. `409` si todavía no tiene lugar (sigue compitiendo o está
  descalificado en el pesaje), salvo en Festival, donde todos reciben. `DELETE` lo desmarca (un error de la mesa).
  `404` si la inscripción no existe.
- `GET /categories/{id}/scoresheet`: los datos del acta. `tournament_name`, `tournament_date`, `tournament_location`,
  `category_id`, `category_name`, `area_name`, `matches` (los combates de la llave por ronda y `slot`, con los dos lados
  —nombre y club—, los rounds con sus puntos, `winner_id`/`winner_name`, `win_method`, `forfeited_athlete_id` y
  `finished_at`) y `places` (como en la premiación). Una categoría sin llave (un inscrito o Festival) trae `matches`
  vacío. Nunca CI, fecha de nacimiento ni peso. El frontend imprime: la API no genera el documento. De una categoría de
  poomsae (0.14.0) responde `422`: el acta es de combates.
- **Poomsae** (0.14.0): `awards` trae una fila por competidor de las categorías de poomsae, con las de combate y por
  categoría. `place_min` y `place_max` son iguales: el lugar de su medalla si la lleva (así 1 a 3 son siempre los de
  `GET /podiums`) y, si no, el de `GET /categories/{id}/poomsae-ranking`. El único inscrito sin medalla (puntaje bajo
  los mínimos) es 1 y se le puede marcar la entrega: qué recibe lo decide la persona. Sin puntaje, `place_min` y
  `place_max` nulos y marcar la entrega da `409`.

## Poomsae: puntajes y clasificación (0.14.0, en construcción)

Una categoría de poomsae (`discipline` `poomsae`) no tiene llave: es una lista de competidores con su puntaje final (0 a
10, hasta 4 decimales; el sistema de pulsadores del club ya promedia jueces, formas y desempate). No hay empates.

- `PUT /registrations/{id}/poomsae-score` con `{"score": 7.835}` (mesa de control o admin): carga el puntaje, una sola
  vez y solo con el torneo `in_progress`. Responde `registration_id`, `score`, `recorded_by`, `recorded_at` (UTC) y
  `corrections`. Reenviar el mismo puntaje (un reintento) responde `200` con lo ya cargado y no cambia nada. `409` si el
  torneo no está en curso o el competidor ya tiene otro puntaje; `422` si la inscripción es de
  combate, el puntaje tiene más de 4 decimales, sale de 0 a 10 o es igual al de otro competidor de la categoría (se carga
  el del desempate); `404` si no existe.
- `POST /registrations/{id}/poomsae-score/corrections` con `{"score": 7.9}` o `{"score": null}` (solo admin): reemplaza
  el puntaje (`null` lo borra y la mesa lo puede volver a cargar; responde `204` sin cuerpo; sin `score` es `422`) y anota quién, cuándo y el valor
  anterior. Hasta `correction_window_minutes` desde la carga original (`409` después, sin puntaje o con el torneo fuera
  de `in_progress`); `422` con las mismas reglas que al cargar (igualar el suyo propio es válido).
  `GET .../poomsae-score/corrections` (solo admin): la bitácora, la más vieja primero (`corrected_by`, `corrected_at`,
  `previous_score`).
- `PUT /registrations/{id}/poomsae-absence` con `{"reason": "no_show"}` o `"withdrawn"` (mesa de control o admin, torneo en
  curso): marca que el competidor no se presentó o se retiró; `200` con `registration_id` y `reason`. `409` si ya tiene
  puntaje (el admin lo corrige a nulo primero) o si el torneo no está en curso; `422` en una inscripción de combate. A un
  ausente no se le carga puntaje (`409`). `DELETE` (`204`) quita la marca; sin marca también da `204`, así un reintento no falla. `GET /registrations`
  trae `poomsae_absence` (`no_show`, `withdrawn` o `null`).
- `GET /categories/{id}/poomsae-ranking`: `registration_id`, `athlete_id`, `name`, `club_name`, `score`, `place` y
  `absence`, por puntaje descendente; después los sin puntaje (por nombre, con `score` y `place` nulos) y al final los
  ausentes (`absence` con el motivo, sin lugar ni medalla; marcar su entrega de premio da `409`). Público con la visibilidad
  de `/registrants` (sin token: `404` en `draft`, `403` antes del Pesaje; con token, siempre). `422` en una categoría de
  combate. Nunca CI, fecha de nacimiento ni peso.
- `POST /tournaments/{id}/finish` da `409` «Faltan puntajes de poomsae en: A, B» (los nombres de las categorías) si alguna
  categoría de poomsae tiene competidores sin puntaje y sin marca de ausente.

## Cuentas e inscripción pública (0.13.0, en construcción)

Instructores, padres y atletas tienen una **cuenta** con Firebase. El login del admin y del equipo
(`POST /auth/login`) no cambia: son dos tipos de token que no se mezclan.

### Cómo usar Firebase desde el frontend

1. El frontend crea la cuenta e inicia sesión con Firebase Authentication (correo y contraseña); la API no tiene
   registro propio. Firebase manda el correo de verificación y el de recuperar la contraseña.
2. Pide el ID token (`user.getIdToken()`, que Firebase renueva solo cada hora) y lo manda en cada request:
   `Authorization: Bearer <idToken>`. La API lo verifica con las claves públicas de Google y el id del proyecto
   (`FIREBASE_PROJECT_ID`); el frontend tiene que usar ese mismo proyecto de Firebase.
3. El primer request con un token nuevo crea la cuenta (`GET /api/v1/account` es el natural). El correo tiene que estar
   verificado: si no, `403` «Verifica tu correo para continuar».

Errores del token: `401` «Token inválido» o «El token venció; inicia sesión de nuevo» (pedir otro con `getIdToken(true)`),
`503` «No se pudo verificar la sesión; intenta de nuevo» (la API no pudo bajar las claves de Google: reintentar), `401`
también si el admin desactivó la cuenta. Un token de cuenta solo sirve en `/api/v1/account`; en un endpoint del admin
o del equipo da `403`, y uno del login del admin o del equipo en `/account` da `403` «Esta acción es solo para
cuentas». En las lecturas públicas con token opcional, un token de cuenta se trata como sin token.

### La cuenta (`/api/v1/account`)

| Endpoint | Qué hace |
|---|---|
| `GET /account` | `id`, `email`, `name`, `is_active`; crea la cuenta al primer login y actualiza correo y nombre desde el token. |
| `GET` y `POST /account/athletes` | Sus atletas (solo los suyos, con CI, fecha de nacimiento y peso) y crear uno (mismo body que `POST /athletes`; el `club_id` es de `GET /clubs`). Responde con `account_id` y `similar_athlete_ids`. |
| `GET` y `PATCH /account/athletes/{id}` | Ver y editar uno suyo, con la misma regla que `PATCH /athletes/{id}` (incluido `confirm_withdrawal`). |
| `GET /account/athletes/{id}/eligible-categories?tournament_id=` | Las categorías donde encaja (una por modalidad: combate y poomsae). |
| `GET /account/registrations` (`tournament_id` opcional) | Las inscripciones de sus atletas, con pesos. |
| `POST /account/registrations` | `{"athlete_id", "category_id"}`: inscribe al instante, sin aprobación, solo con el torneo en `registration_open` (`409` si no), si encaja (`422`) y no está ya inscrito en esa categoría ni en otra de la misma modalidad del torneo (`409`). |
| `DELETE /account/registrations/{id}` | Retira la inscripción, aunque la haya hecho el organizador, mientras sigan abiertas (`409` después: desde el pesaje retira solo el admin). |

- Un atleta o una inscripción que no es de la cuenta responde `404`, igual que si no existiera.
- **CI repetido:** crear o editar con un CI que ya tiene otro atleta da `409` «Ya existe un atleta con ese CI. Pídele
  al organizador que lo vincule a tu cuenta». Nunca se vincula solo con el CI: lo hace el admin.
- **Límite:** una cuenta puede tener hasta 200 atletas (`422` al pasarlo). Un torneo en preparación no existe para ella (`404`).
- **Duplicados sin CI:** (también `POST` y `PATCH /athletes` del admin) `similar_athlete_ids` trae los ids de atletas con el mismo nombre (sin tildes ni mayúsculas) y la
  misma fecha de nacimiento. Es solo un aviso, el atleta se guardó: mostrarlo como «puede que ya exista; habla con el
  organizador». El id no da acceso a ese atleta (`404`).
- Los clubes son los de `GET /clubs`; si falta el suyo, lo crea el admin (la cuenta recibe `403` en `POST /clubs`).

### El admin y las cuentas

- `GET /api/v1/accounts?q=` lista las cuentas por correo (`id`, `email`, `name`, `is_active`); `q` busca en correo y
  nombre sin distinguir mayúsculas ni tildes.
- `PATCH /api/v1/accounts/{id}` `{"is_active": false}` desactiva (su próximo request da `401`); `true` reactiva. No se
  borran cuentas.
- `PUT /api/v1/athletes/{id}/account` `{"account_id": 3}` vincula un atleta a una cuenta (si tenía otra, pasa a esta);
  `DELETE` lo deja sin cuenta. Las inscripciones no cambian. Cada atleta trae `account_id`.
- `POST /registrations` del admin sigue igual y deja `registered_by_account_id` en `null`; las que hace una cuenta lo
  traen con el id de la cuenta.

## Atletas

**Cuenta:** cada atleta trae `account_id`, la cuenta que lo maneja, o `null` si no tiene (ver «Cuentas e inscripción
pública (0.13.0)»).

**Estatura:** `height_cm` es opcional, un entero de 50 a 250 (cm); fuera de rango o con decimales responde `422`.
Solo informa: ninguna regla de categorías la usa. Como el peso, no sale en los endpoints públicos.

**Buscar:** `GET /api/v1/athletes?q=texto` devuelve los atletas cuyo nombre o CI contienen el texto, sin
distinguir mayúsculas ni tildes (`perez` encuentra a `Pérez`). Sin `q`, o con `q` vacío, devuelve todos.

**Editar:** `PATCH /api/v1/athletes/{id}` cambia solo los campos que se envían. Para quitar el CI se envía
`"ci": null` (o `""`); para quitar la estatura, `"height_cm": null`. Si el cambio de **género, peso, grado o fecha de nacimiento** deja al atleta fuera de una categoría en la que
está inscrito:

- En un torneo **con inscripciones abiertas**, y para el admin también **en pesaje**, responde `409` y no cambia nada;
  `detail` nombra las categorías afectadas. Para aceptarlo, repetir la misma petición con `?confirm_withdrawal=true`:
  el atleta se guarda y su inscripción **pasa sola** a la categoría de la misma modalidad del mismo torneo donde ahora encaja (pesaje
  `pending` sin pesos, `not_required` en Festival; si hay varias, la que no es Festival de menor id), y se informa en
  `moved_registrations` (`registration_id`, `category_id`). Solo si no encaja en ninguna se la retira
  (`withdrawn_category_ids`). Atención: antes confirmar siempre borraba la inscripción; ya no.
- En un torneo **en pesaje** (cuenta) o **en curso** (todos) responde `409` aunque se envíe `confirm_withdrawal=true`:
  ese cambio no se puede hacer (la cuenta pide la corrección al admin).
- En un torneo **finalizado** se permite y la inscripción queda como estaba.

Los dos `409` solo se distinguen por el texto. Lo práctico es mostrar `detail` al usuario y ofrecer
"confirmar" una vez: si la petición confirmada vuelve a dar `409`, el cambio no es posible.

## Ciclo de vida de un torneo

Un solo camino, que solo avanza: `draft` → `registration_open` → `weigh_in` → `in_progress` → `finished`. El estado
no se cambia con `PATCH` sino con acciones (`409` si se repite una o se salta un paso), salvo el paso a `weigh_in`,
que ocurre solo al vencer la fecha límite:

- **`draft` (en preparación):** el torneo nace así. Se edita la estructura de categorías
  (`PUT /category-structure`, solo en este estado) y se fija la fecha límite de inscripción con
  `PATCH /tournaments/{id}` y `registration_deadline`. Todavía no se inscribe a nadie.
- `POST /api/v1/tournaments/{id}/open-registration`: de `draft` a `registration_open`. Exige una fecha límite futura
  (`409` si falta o ya pasó). Con las inscripciones abiertas se inscribe y se retira a los atletas
  (`POST` y `DELETE /registrations`); el admin también las corrige en `weigh_in` (ver «Inscripciones»); en cualquier otro estado eso responde `409`.
- **Fecha límite (`registration_deadline`):** se envía en ISO 8601 **con zona horaria** (sin zona, `422`), por
  ejemplo `2027-03-01T23:59:00-04:00`, y se devuelve siempre en UTC (`2027-03-02T03:59:00Z`): mostrarla en hora de
  Bolivia. Tiene que ser futura y caer antes del día del torneo, contando el día en UTC (`422`): en hora de Bolivia,
  a más tardar a las 19:59 de la víspera. Mientras se puede mover, la fecha del torneo tampoco puede pasar a ese día
  o antes (`422`); después sí (un torneo postergado). Se puede mover en `draft` y en `registration_open`; una vez vencida
  (`weigh_in` en adelante), `409`. `null` la borra, solo en `draft`.
- **Fecha del torneo (`date`):** con atletas inscritos no puede pasar a otro año (`409`), en ningún estado: la edad de
  cada atleta se cuenta por el año del torneo, y otro año lo sacaría de su división de edad. Dentro del mismo año se
  puede mover (con el límite de la fecha límite de arriba).
- **`weigh_in` (pesaje):** el torneo entra solo cuando vence la fecha límite; no hace falta ninguna acción. Para
  cerrar antes, `POST /api/v1/tournaments/{id}/close-registration` (el botón «Pasar a Pesaje»): la fecha límite
  pasa a ser ahora. Solo desde `registration_open`. En este estado se pesa (ver «Pesaje»).
- `POST /api/v1/tournaments/{id}/start`: de `weigh_in` a `in_progress` (desde cualquier otro estado, `409`). Cierra el
  pesaje: los `pending` pasan a `no_show` y los que quedaron sin decidir (`failed_first`, `second_allowed`) a
  `disqualified`. La respuesta es el torneo más `not_weighed_in`, la lista de los que quedaron en `no_show` con este
  inicio (inscripción, atleta, nombre, club y categoría), para mostrarla. Además sortea la llave de cada categoría con
  2 o más inscritos, salvo Festival: ya no hay `POST /categories/{id}/bracket` (`405`), la llave se lee con `GET`. La
  primera ronda separa a los del mismo club cuando se puede y empareja a cada descalificado con un habilitado. Las
  llaves no se re-sortean. Con el torneo en curso se cargan los resultados; en otro estado, `409`.
- `POST /api/v1/tournaments/{id}/finish`: de `in_progress` a `finished`, los resultados quedan como
  definitivos. Exige que no queden combates por jugar: si falta alguno responde `409` y `detail` nombra las
  categorías pendientes. Festival no cuenta: no tiene combates.

**Festival** (`is_festival: true` en la categoría) no tiene llave: `has_bracket` es siempre `false` y se muestra la lista
de inscritos (`/registrants`; son dos categorías, una por género). Una categoría con un solo inscrito tampoco tiene
llave, pero es `is_festival: false`.

**Qué se ve sin token.** Las lecturas públicas aceptan token opcional y, con token, devuelven todo. Sin token:

- Un torneo en `draft` no existe: `GET /tournaments` no lo lista, y el torneo, su estructura, sus categorías (también
  en `GET /categories`), sus inscritos y sus llaves responden `404`.
- La lista de inscritos (`GET /categories/{id}/registrants`) es pública **desde el Pesaje**: con las inscripciones
  abiertas responde `403`. Por lo mismo, el filtro `has_registrants` de `GET /categories` solo se acepta junto con un
  `tournament_id` de un torneo en `weigh_in`, `in_progress` o `finished`; si no, `403`.
- Un token inválido o vencido responde `401` también en estas lecturas: si la sesión venció, hay que volver a
  iniciarla o dejar de mandar el token.

La vista pública del frontend no muestra los torneos en preparación ni los inscritos antes del Pesaje aunque haya
sesión de admin. Mientras una categoría no tiene llave, lo que se muestra al público es la lista de inscritos: con
`has_bracket` y `/registrants` (ver «Recorrer los datos»).

### Pesaje

El peso oficial vive en la inscripción (`weigh_in_status`, `first_weight_kg`, `second_weight_kg`); el `weight_kg` del
atleta queda como el peso declarado. Todo esto exige token y torneo en `weigh_in` (`409` en otro estado). Los límites de
la categoría son inclusivos y no hay tolerancia. Que el atleta no entre no es un error: responde `200` y el estado lo dice.

1. `POST /api/v1/registrations/{id}/weigh-in` con `{"weight_kg": 48.3}` (un decimal): si entra, `cleared`; si no,
   `failed_first`.
2. Con `failed_first` el admin elige (las confirmaciones son del frontend): `POST .../second-weigh-in` (pasa a
   `second_allowed`) o `POST .../disqualify` (pasa a `disqualified`).
3. Con `second_allowed`, otro `POST .../weigh-in`: si entra, `cleared`; si no, `disqualified`.
4. `DELETE .../weigh-in` corrige un error de carga: vuelve la inscripción a `pending` y borra los dos pesos.

Las inscripciones de Festival nacen en `not_required` (no se pesa) y estas acciones responden `409`. Un estado que no
admite la acción también da `409`, con `detail` explicando el estado. El estado del pesaje es público desde el Pesaje
(`GET /categories/{id}/registrants`), pero ahí `failed_first` y `second_allowed` se ven como `pending` hasta que haya
resultado (hay menores: en público no se muestra que alguien no entró en el primer pesaje); los kilos solo con token.

## Correos de cierre de inscripciones (0.13.0)

Al vencer la fecha límite de inscripción (o al usar `close-registration`, que la pone en ahora) el servidor arma, una
sola vez por torneo, un correo por cada cuenta con atletas suyos inscritos (torneo, y por atleta nombre, categoría y
modalidad; nunca CI, fecha de nacimiento ni peso) y una copia para el organizador (`ORGANIZER_EMAIL`) con la lista de
cada cuenta. Una cuenta desactivada no recibe el suyo, pero sus atletas van en la copia. Un vigilante dentro del servidor lo revisa al arrancar y cada minuto. Los correos de Firebase
(verificación, contraseña) no pasan por acá.

Todo correo se guarda primero en una bandeja que ve el admin. Con la clave de Brevo configurada en el servidor sale solo
(`pending` → `sent`; si Brevo falla se reintenta cada minuto, hasta 5 veces, y queda `failed`; si Brevo está caído, sin red o con `429`/`5xx`, solo el primer correo gasta su intento y el resto espera `pending`; el plan gratis permite
300 por día y lo que sobra sale al día siguiente). Si Brevo rechaza la clave (`401`/`403`) el correo queda `held`
con el error en `last_error`, sin gastar intentos. Sin clave quedan `held`, sin enviarse, y no salen solos si la clave
se configura después.

- `GET /tournaments/{id}/outbox` (solo admin): los correos del torneo por id, con `to_email`, `subject`, `body`,
  `status` (`pending`, `sent`, `failed`, `held`), `attempts`, `last_error`, `created_at` y `sent_at`. `account_id` es
  nulo en la copia del organizador. `404` si el torneo no existe.
- `POST /tournaments/{id}/outbox/retry` (solo admin): vuelve a `pending` los `held` y `failed` (`attempts` en 0, sin
  `last_error`) y responde con la bandeja; el vigilante los envía en su vuelta siguiente. `409` «No hay clave de Brevo
  configurada» si el servidor no tiene la clave; `404` si el torneo no existe.

## Errores

Los errores responden `{"detail": "mensaje en español"}`, pensado para mostrarlo tal cual:

| Código | Significa | Ejemplos |
|---|---|---|
| `400` | Falta algo previo para poder hacerlo | cargar un round sin los dos atletas definidos |
| `401` | Falta el token, es inválido o venció | volver a iniciar sesión |
| `403` | Lectura que sin token no se ve | lista de inscritos y filtro `has_registrants` antes del Pesaje, sin token |
| `404` | No existe | id inexistente; llave todavía no sorteada; ruta mal escrita («No existe esa ruta») |
| `405` | La ruta existe pero no con ese método | `DELETE /clubs`: «Esta ruta no acepta DELETE; acepta POST» (los métodos válidos también van en la cabecera `Allow`) |
| `409` | Choca con datos existentes o con el estado actual | nombre de club o CI repetido; atleta ya inscrito en esa u otra categoría de su modalidad del torneo; combate ya terminado, o `bye`, `walkover` o `no_contest` (no admiten rounds); retiro de un combate que no está pendiente o sin sus dos atletas; corrección de un combate sin resultado corregible, fuera del plazo, con el torneo terminado o cuyo combate siguiente ya se peleó; deshacer un retiro cuyo combate siguiente ya avanzó; round que no es el siguiente; torneo que ya empezó o que todavía tiene combates por jugar; edición de atleta (ver arriba) |
| `422` | No cumple una regla, o el cuerpo no tiene el formato esperado | atleta que no encaja en la categoría; round empatado; retiro de un atleta que no es lado del combate; fecha inválida |

Un combate que todavía no tiene sus dos atletas responde distinto según la acción: `400` al cargar un round y `409` al
registrar un retiro o llamarlo a la mesa de inspección. Se dejó así para no cambiar códigos ya publicados: conviene
tratar los dos igual («todavía no se puede») y mostrar el `detail`, que en los tres casos empieza con «El combate
todavía no tiene ambos atletas definidos».

En los `422` de formato (campo faltante, tipo incorrecto), `detail` no es un texto sino una **lista** con
el formato estándar de FastAPI (`loc`, `msg`, `type` por cada error). `msg` viene en español y se puede mostrar junto al
campo que nombra `loc` (por ejemplo `["body", "name"]`): «Falta este campo», «Puede tener hasta 120 caracteres»,
«Tiene que ser 250 o menos», «Tiene que ser uno de: 'male' o 'female'», o el texto de la regla, como el del CI. Sin
cuerpo, `loc` es `["body"]` y `msg` «Falta el cuerpo de la petición». Para decidir en código, usar `type`, que sigue en
inglés y no cambia. Cada endpoint de `/docs` lista los códigos que puede devolver.

Cada texto tiene un largo máximo, que `/docs` muestra como `maxLength` (por ejemplo 120 para el nombre de un club o
atleta y 150 para el nombre de un torneo): conviene usarlo como `maxlength` del input. Pasarse responde `422`.

Los nombres de club, atleta, torneo (y su lugar), área y llave de exhibición se guardan sin los espacios del principio
y del final, y no pueden quedar vacíos ni ser solo espacios: `422` con `msg` «No puede quedar vacío» (`type`
`string_too_short`). Así «Dojang Central » choca con «Dojang Central» (`409`) en vez de crear un segundo club.

Los ids (en la ruta o en filtros como `?tournament_id=`) van de -2147483648 a 2147483647; fuera de ese rango responde
`422`. Un id dentro del rango que no existe sigue dando `404`.

## Valores de los enums

Viajan en inglés; para mostrarlos al usuario, esta es la traducción sugerida:

| Campo | Valor | Se muestra como |
|---|---|---|
| `status` de un torneo | `draft` / `registration_open` / `weigh_in` / `in_progress` / `finished` | En preparación / Inscripciones abiertas / Pesaje / En curso / Finalizado |
| `weigh_in_status` de una inscripción | `pending` / `failed_first` / `second_allowed` / `cleared` / `disqualified` / `no_show` / `not_required` | Sin pesar / No entró en el primer pesaje / Segundo pesaje habilitado / Habilitado / Descalificado / No se presentó / No se pesa (Festival) |
| `status` de un combate | `pending` / `bye` / `finished` / `walkover` / `no_contest` | Pendiente / Pase directo / Finalizado / Ganado sin pelear (W.O., también por retiro) / Sin combate |
| `phase` de un combate | `pending` / `called` / `ready` | En cola / Llamado a inspección / Listo |
| `win_method` de un combate | `points` / `withdrawal` / `disqualification` | Por puntos / Por retiro / Por descalificación |
| `roles` de un usuario | `admin` / `control_table` / `inspector` / `weigh_in` / `awards` | Administrador / Mesa de control / Inspector / Pesaje / Premiación |
| `gender` | `male` / `female` | Masculino / Femenino |
| `grade` de un atleta | `kup_10` … `kup_1` / `dan` | 10mo Kup … 1er Kup / Dan |
| `discipline` | `sparring` / `poomsae` | Combate / Poomsae (formas) |

### Pantalla en vivo, cola y «Mis combates» (públicos)

Sin token. Un torneo en `draft` sin token responde `404`; todo trae solo nombres, clubes, área, número, hora, fase y
resultado (nunca CI, fecha de nacimiento ni peso).

- `GET /areas/{id}/queue`: todos los combates del área (terminados incluidos) por `queue_position`, cada uno con
  `phase`, `estimated_start_at` (UTC; **nula** sin `matches_start_at` o si el combate ya terminó), nombres, clubes,
  `area_name`/`area_color` y su resultado. La hora se calcula al leer: reordenar o mover un combate la actualiza sola.
- `GET /tournaments/{id}/athletes/{athlete_id}/matches` y `.../clubs/{club_id}/matches`: «Mis combates», por área
  (`id`) y número. Un combate aparece cuando el atleta ya está en él; los pases directos no, los `walkover` sí.
  Antes de iniciar, lista vacía.
- `GET /tournaments/{id}/live`: `areas` por `id`, cada una con `current_match` (el combate con rounds cargados;
  nulo si no hay) y `next_matches` (los pendientes en orden, con `phase` y `estimated_start_at`). No hay marcador en
  vivo: solo los `round_scores` ya cargados. Sirve el `ETag`: pedir con `If-None-Match` y recibir `304` sin cuerpo
  mientras nada cambie (`fetch(url, {cache: 'no-cache'})` lo hace solo).
- `GET /tournaments/{id}/live/stream` (SSE, `new EventSource(url)`): al conectar llega `snapshot` (igual al `GET`
  de `/live`). Después, `area` (el área entera, para reemplazar la que tiene ese `id`) cuando cambia su cola o su
  combate en curso, y `snapshot` otra vez si cambian las áreas o el estado del torneo, o si el cliente quedó muy atrás.
  Cada 15 s sin cambios llega `: ping`. El servidor cierra a los 30 minutos y ante un reinicio; `EventSource` reconecta
  solo y recibe `snapshot`. Si se usa `fetch` en vez de `EventSource`, reconectar a mano.
- Límite: el contador de versión y la caché de eventos viven en memoria de **un solo proceso** (un worker de
  uvicorn). Con varios workers habría que sacar la versión de la base (`LISTEN/NOTIFY`).

## Ejemplo de flujo con `curl`

Los ids (`1`) son ilustrativos: en una base con datos hay que usar el `id` que devuelve cada `POST`.

```bash
BASE=https://taekwondo-tournament-manager-dev.onrender.com

# 1) Iniciar sesión y guardar el token
TOKEN=$(curl -s -X POST $BASE/api/v1/auth/login -d "username=admin&password=TU_CLAVE" \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['access_token'])")
AUTH="Authorization: Bearer $TOKEN"
JSON="Content-Type: application/json"

# 2) Club y torneo (nace con sus categorías ya creadas)
curl -s -X POST $BASE/api/v1/clubs -H "$AUTH" -H "$JSON" -d '{"name": "Dojang Central"}'
curl -s -X POST $BASE/api/v1/tournaments -H "$AUTH" -H "$JSON" \
  -d '{"name": "Copa Cochabamba", "date": "2027-03-15", "location": "Cochabamba, Bolivia"}'

# 2b) Fecha límite de inscripción (con zona horaria) y abrir las inscripciones
curl -s -X PATCH $BASE/api/v1/tournaments/1 -H "$AUTH" -H "$JSON" \
  -d '{"registration_deadline": "2027-03-01T23:59:00-04:00"}'
curl -s -X POST $BASE/api/v1/tournaments/1/open-registration -H "$AUTH"

# 3) Atletas, la categoría en la que encajan e inscripciones (repetir por cada atleta; sin 2 inscritos no hay llave)
curl -s -X POST $BASE/api/v1/athletes -H "$AUTH" -H "$JSON" \
  -d '{"name": "Mateo Quispe", "ci": "1234567", "birth_date": "2012-03-14", "gender": "male",
       "grade": "kup_6", "weight_kg": 38.5, "club_id": 1}'
CATEGORY=$(curl -s "$BASE/api/v1/athletes/1/eligible-categories?tournament_id=1" -H "$AUTH" \
  | python3 -c "import json,sys; print(json.load(sys.stdin)[0]['id'])")
curl -s -X POST $BASE/api/v1/registrations -H "$AUTH" -H "$JSON" -d "{\"athlete_id\": 1, \"category_id\": $CATEGORY}"

# 4) Pasar a Pesaje (o esperar a la fecha límite), pesar a cada inscrito (la inscripción 1 es la del paso 3), iniciar
#    el torneo (sortea las llaves) y consultar la de la categoría (pública)
curl -s -X POST $BASE/api/v1/tournaments/1/close-registration -H "$AUTH"
curl -s -X POST $BASE/api/v1/registrations/1/weigh-in -H "$AUTH" -H "$JSON" -d '{"weight_kg": 38.5}'
curl -s -X POST $BASE/api/v1/tournaments/1/start -H "$AUTH"
curl -s $BASE/api/v1/categories/$CATEGORY/bracket

# 5) Cargar un round: su número (el siguiente) y los puntos; no admite empates
curl -s -X POST $BASE/api/v1/matches/1/rounds -H "$AUTH" -H "$JSON" \
  -d '{"round_number": 1, "red_points": 12, "blue_points": 5}'
```
