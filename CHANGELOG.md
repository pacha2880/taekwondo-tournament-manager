# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versionado
según [Semantic Versioning](https://semver.org/lang/es/). La versión vive en
[`app/version.py`](app/version.py) y se muestra en `/health`.

Mientras la versión sea `0.y.z` (desarrollo inicial) la API puede cambiar entre versiones
minor. Las reglas de las migraciones de base de datos están en
[`.claude/rules/migraciones.md`](.claude/rules/migraciones.md).

## [Unreleased]

### Added
- Los combates suman `in_combat` (aditivo, en todo `MatchRead`: combate, llave, colas, «mis combates» y la foto en
  vivo): `true` mientras se pelea, es decir `status` `pending` con al menos un round cargado. Antes el frontend tenía
  que deducirlo de `status` y `round_scores`. No cambia ningún campo existente.
- El admin corrige hasta iniciar (0.13.0): con el torneo en `weigh_in`, `POST` y `DELETE /registrations` ya no dan `409`
  para el admin (inscribe, con las mismas reglas de encaje, y retira con pesaje cargado o sin él), y `PATCH
  /athletes/{id}` pide confirmar (`confirm_withdrawal`) cuando el cambio saca al atleta de su categoría, como con las
  inscripciones abiertas (ver «Changed»). Nuevo `PATCH /registrations/{id}` (solo admin) con
  `{"category_id": …}`: pasa la inscripción a otra categoría del mismo torneo donde el atleta encaje y reinicia el
  pesaje (`pending` sin pesos, `not_required` en Festival). Con el torneo iniciado, todo eso sigue dando `409`. La
  cuenta no cambia: no inscribe ni retira desde el pesaje. No se reenvían los correos de cierre.
- Categorías de poomsae (0.14.0): cada torneo trae ahora 242 categorías (212 de combate y 30 de poomsae: grupo de grado × edad × género, sin peso ni Festival), cada una con su `discipline`, y `GET /categories` suma el filtro `discipline` (`sparring` o `poomsae`). Cambio de comportamiento: sin filtro, el listado ya incluye las de poomsae; el frontend que solo quiere combate usa `discipline=sparring`. Un atleta se inscribe en una categoría de combate y en una de poomsae del mismo torneo (a lo sumo una por modalidad; `409` con «otra categoría de combate/poomsae»); la de poomsae no se pesa (`not_required`, y cargarle un peso da `409` «Esta inscripción no necesita pesaje»). `PUT /tournaments/{id}/category-areas` acepta `discipline`; poomsae no entra a la cola ni se sortea.
  Cambios de comportamiento para el frontend: `GET /athletes/{id}/eligible-categories` y `GET /account/athletes/{id}/eligible-categories` incluyen ahora las de poomsae (una de combate y una de poomsae por atleta); `PATCH /registrations/{id}` da `422` si la categoría nueva es de otra modalidad; `PATCH /athletes/{id}` con `confirm_withdrawal` mueve la inscripción solo a una categoría de su misma modalidad; el `409` de pesaje de una inscripción que no se pesa dice ahora «Esta inscripción no necesita pesaje» (también en Festival). Textos nuevos: `409` «El atleta ya está inscrito en otra categoría de combate de este torneo» / «...de poomsae de este torneo»; `422` de `PATCH /registrations/{id}` «El cambio de categoría es dentro de la misma modalidad»; los `422` de `PUT .../category-areas` sin selector o con `category_ids` y filtros a la vez ahora nombran también la modalidad.
- Poomsae, primera parte (0.14.0): `discipline` suma el valor `poomsae` (las categorías vienen en la entrada anterior). La
  estructura de categorías suma, en cada grupo de grado, `poomsae_min_gold`, `poomsae_min_silver` y
  `poomsae_min_bronze`: el puntaje mínimo (0 a 10, hasta 4 decimales) para que el único inscrito de una categoría de
  poomsae lleve cada medalla; nulos por defecto, se editan con el `PUT` de la estructura en `draft` y no pueden ir de
  menor a mayor (`422`). La vista previa de la estructura (`categories`) trae `discipline`.
- Puntajes de poomsae (0.14.0): `PUT /registrations/{id}/poomsae-score` (mesa de control o admin) carga el puntaje final
  una vez, de 0 a 10 con hasta 4 decimales y sin empates dentro de la categoría; `POST` y `GET
  /registrations/{id}/poomsae-score/corrections` (solo admin) corrigen dentro de `correction_window_minutes` con
  bitácora; `GET /categories/{id}/poomsae-ranking` es la clasificación pública (nombre y club, sin CI, fecha de
  nacimiento ni peso). Corregir con `score` `null` borra el puntaje y responde `204` sin cuerpo. `POST /tournaments/{id}/finish` da `409` si falta algún puntaje de poomsae (con los nombres de las categorías).
- Medallas, ranking y premiación de poomsae (0.14.0): `GET /tournaments/{id}/podiums` incluye las categorías de poomsae (en el orden de `GET /categories`, con `without_fight` siempre `false`): oro, plata y un solo bronce para el 1.º, 2.º y 3.º puntaje; el único inscrito lleva la medalla que alcanza su puntaje con los mínimos de su grupo de grado (nulo = sin mínimo; por debajo del de bronce, ninguna) y, con dos o más inscritos, un solo competidor con puntaje es oro. Se calculan con los puntajes cargados, así que son provisionales mientras la mesa carga. `GET /tournaments/{id}/ranking` suma esas medallas con los mismos `points_gold`, `points_silver` y `points_bronze` (cuentan en `gold`, `silver` y `bronze`, nunca en `without_fight`). `GET /tournaments/{id}/awards` trae una fila por competidor de poomsae con `place_min` = `place_max`: el de su medalla si la lleva y, si no, el de la clasificación (el único inscrito sin medalla es 1); sin puntaje, nulos, y `PUT /registrations/{id}/award` da `409`. `GET /categories/{id}/scoresheet` de una categoría de poomsae da `422` (el acta es de combates). `exhibition-candidates` nunca incluye poomsae.
- Ausente en poomsae (0.14.0): `PUT /registrations/{id}/poomsae-absence` con `{"reason": "no_show" | "withdrawn"}` y `DELETE` (mesa de control o admin, torneo en curso) marcan y desmarcan a un competidor que no se presentó o se retiró; `finish` exige a cada competidor de poomsae puntaje o esa marca. Campos nuevos aditivos: `poomsae_absence` en las inscripciones y `absence` en `GET /categories/{id}/poomsae-ranking` (los ausentes van al final, sin lugar ni medalla). Con puntaje cargado, marcar da `409`; a un ausente no se le carga puntaje (`409`). Migración `a7c2e9d4b813` (columna nula; el downgrade la borra).
- Migración de poomsae (0.14.0): para volver a un tag ≤ 0.13.x sobre una base ya migrada hay que correr su downgrade
  (`alembic downgrade -1`), que borra las categorías de poomsae con sus inscripciones y puntajes.
- Correos al vencer la fecha límite de inscripción (0.13.0): una sola vez por torneo, cada cuenta con atletas suyos
  inscritos recibe su lista y el organizador una copia en un solo correo (`ORGANIZER_EMAIL`), por Brevo. Un vigilante
  dentro del servidor revisa al arrancar y cada minuto. Sin `BREVO_API_KEY` los correos quedan `held` en la bandeja.
  Nuevos `GET /tournaments/{id}/outbox` y `POST /tournaments/{id}/outbox/retry` (solo admin).
- Cuentas con Firebase (0.13.0): el frontend inicia sesión con Firebase y manda el ID token (`Authorization: Bearer
  <idToken>`) a `/api/v1/account`. `GET /account` crea la cuenta al primer login; el correo debe estar verificado
  (`403` si no). La cuenta crea, edita y ve solo sus atletas (`/account/athletes`, con la misma regla que el admin;
  un CI que ya existe da `409` para pedirle al organizador que lo vincule), inscribe a sus atletas en las categorías
  donde encajan mientras las inscripciones están abiertas, sin aprobación, y las retira (`/account/registrations`).
  El admin lista y desactiva cuentas (`GET /accounts`, `PATCH /accounts/{id}`) y vincula un atleta a una
  (`PUT` y `DELETE /athletes/{id}/account`). Variable de entorno nueva: `FIREBASE_PROJECT_ID` (sin ella, los tokens de
  Firebase dan `401`). Un token de Firebase en un endpoint del admin o del equipo da `403`.
- Aviso de atletas duplicados sin CI: crear o editar un atleta de la cuenta responde `similar_athlete_ids` (mismo
  nombre sin tildes ni mayúsculas y misma fecha de nacimiento); no bloquea.
- Los atletas traen `account_id` (la cuenta que los maneja, `null` sin cuenta) y las inscripciones
  `registered_by_account_id` (la cuenta que inscribió; `null` si fue el organizador).
- `POST` y `PATCH /athletes` (admin) también responden `similar_athlete_ids`. Una cuenta puede tener hasta 200 atletas
  (`422` al pasarlo). Un torneo en preparación no existe para las cuentas (`404`).
- Aviso: una lectura de token opcional con un token `RS256` (de Firebase) puede dar `503` si no se pueden bajar las
  claves de Google.
- Permisos por rol (0.12.0): cada endpoint acepta los roles de la tabla de `docs/API.md` («Qué puede cada rol») y el
  admin siempre. Mesa de control: llamar, cargar rounds, retiros (y deshacerlos) y el acta; inspector: marcar la
  inspección; pesaje: `GET /registrations`, pesos, segundo pesaje y descalificación por peso; premiación: la
  premiación y el acta. Un rol sin permiso recibe `403`. Lo que no está en la tabla sigue solo para el admin; para el
  admin nada cambia. Rounds, retiros, correcciones y entregas guardan el usuario que los hizo.
- Usuarios del equipo (0.12.0): `POST`, `GET` y `PATCH /team-users` (solo admin; sin borrado, se desactivan; contraseñas
  con Argon2, nunca devueltas) y `GET /auth/me`. `POST /auth/login` también acepta a esos usuarios (mismo `401` si la
  contraseña es mala, el usuario no existe o está desactivado) y su respuesta y su token traen `roles`; el admin del
  `.env` sigue igual, con `roles: ["admin"]`. Los roles y `is_active` se leen de la base en cada request. Un usuario del
  equipo con `admin` puede todo lo del admin; con otro rol recibe `403` en los endpoints de admin y las lecturas de
  token opcional lo tratan como anónimo.
- Día del evento (0.11.0, primeros datos; los endpoints llegan después): todo torneo nace con 2 áreas de competición,
  «Área 1» (`#1E88E5`) y «Área 2» (`#43A047`).
- `Tournament` suma `matches_start_at` (hora de inicio de los combates, nula por defecto; con zona al enviarla, en UTC
  al leerla; `PATCH` hasta iniciar el torneo, `409` después) y `match_duration_minutes` (10 por defecto, de 1 a 60;
  `PATCH` solo en `draft`).
- Las categorías suman `area_id`. Los combates suman `area_id`, `queue_position`, `phase` (`pending`, `called`,
  `ready`; `null` en un combate terminado), `red_inspected`, `blue_inspected` y `finished_at`. El `status` del combate
  no cambia.
- Fases del combate: `POST /matches/{id}/call` (llamar), `DELETE /matches/{id}/call` (deshacer) y `PUT /matches/{id}/inspection` (marcar cada lado inspeccionado; con los dos pasa solo a `ready`). `finished_at` se guarda al cargar el round que decide el combate o un retiro, y se borra al deshacer el retiro.
- `POST /tournaments/{id}/exhibition-brackets` acepta `area_id` (opcional): el área a cuya cola van sus combates, al final
  y por ronda y `slot`; sin él, al final del área con menos carga. `422` si el área no existe o es de otro torneo. Los
  pases directos no entran a la cola; `DELETE /exhibition-brackets/{id}` saca sus combates y deja contiguos los números.
- Áreas: `GET` y `POST /tournaments/{id}/areas`, `PATCH` y `DELETE /areas/{id}`, en cualquier estado del torneo (nombre
  único por torneo, `409`; color `#RRGGBB`). Borrar un área pasa cada categoría (o llave de exhibición) con pendientes
  al final del área con menos carga, en el mismo orden; `409` si es la única o tiene un combate en combate.
- `PUT /tournaments/{id}/category-areas`: asigna el área de muchas categorías a la vez (`category_ids`, o
  `age_division_id` y/o `gender`). Con el torneo en curso, los pendientes de cada categoría que cambió pasan al final
  de la nueva área.
- `POST /tournaments/{id}/start` reparte los combates en la cola de las áreas: cada categoría pelea entera en su área
  (las sin área se reparten equilibrando la cantidad de combates) y la cola va por fase de la llave, de la primera
  ronda a las finales.
- `GET /areas/{id}/queue` (público; la cola con todos sus combates), `PUT /areas/{id}/queue` (reordenar los pendientes)
  y `POST /matches/{id}/move` (pasar un combate pendiente al final de otra área), estos dos solo con el torneo en curso.
- Mesa, roles y correcciones (0.12.0, primeros datos; los endpoints llegan después): `POST /auth/login` suma `roles`
  (el administrador del servidor tiene `["admin"]`). `Tournament` suma `correction_window_minutes` (30 por defecto:
  minutos para corregir un combate). `MatchRead` suma `win_method` (`points`, `withdrawal`, `disqualification`; los
  combates nuevos lo llenan cuando llegue la carga de resultados de la 0.12.0, hasta entonces queda `null`).

- Lo público del día del evento (grupo «Pantalla en vivo»), sin token (con token de admin se ve también un torneo en
  `draft`; sin él, `404`):
  - `GET /areas/{id}/queue`: la cola de un área, terminados incluidos, con la **hora estimada** de cada combate
    (`estimated_start_at`, calculada al leer: el último `finished_at` del área, o `matches_start_at`, más
    `match_duration_minutes` por cada combate no terminado que va antes; nula sin hora de inicio o si ya terminó).
  - «Mis combates»: `GET /tournaments/{id}/athletes/{athlete_id}/matches` y `GET /tournaments/{id}/clubs/{club_id}/matches`,
    por área y número en la cola. Sin pases directos; nunca CI, fecha de nacimiento ni peso.
  - `GET /tournaments/{id}/live` (foto de las áreas, con `ETag` y `304`) y `GET /tournaments/{id}/live/stream` (SSE:
    eventos `snapshot` y `area`, sin marcador en vivo). La foto y los eventos se calculan una vez por versión y los
    comparten todos los clientes; uno que quedó muy atrás recibe `snapshot`.
- `scripts/load_test_live.py`: prueba de carga local del stream (fuera del CI).
- Premiación y datos del acta (0.12.0, grupo «Premiación»; por ahora solo admin, los permisos por rol llegan aparte),
  con el torneo `in_progress` o `finished` (`409` antes):
  - `GET /tournaments/{id}/awards`: una fila por inscripción de cada categoría, por categoría y lugar, con
    `place_min` y `place_max` (1, 2, 3, 4, 5–8, 9–16…; nulos mientras sigue compitiendo, si quedó descalificado en el
    pesaje y en Festival) y si ya se entregó lo suyo. Los lugares 1 a 3 son los del podio, que no cambia. Sin CI, fecha
    de nacimiento ni peso; las llaves de exhibición no entran.
  - `PUT` y `DELETE /registrations/{id}/award`: marcar y desmarcar la entrega, con la hora (UTC) y quién la marcó.
    `409` si todavía no tiene lugar (salvo en Festival, donde todos reciben).
  - `GET /categories/{id}/scoresheet`: los datos del acta de la categoría (torneo, área, combates con rounds, ganador y
    motivo, y los lugares). El frontend imprime; la API no genera el documento.

- Correcciones (0.12.0): `POST /matches/{id}/corrections` (solo admin) reemplaza el resultado entero de un combate ya
  cargado y `GET /matches/{id}/corrections` lee la bitácora (quién, cuándo y el resultado de antes). Hasta
  `correction_window_minutes` (30 por defecto, de 1 a 240, `PATCH` del torneo solo en `draft`) después de cargado el
  resultado y solo con el torneo en curso. Si cambia el ganador, la llave se corrige mientras el combate siguiente no se
  haya peleado (`409` si ya se peleó).
- Abandono y descalificación (0.12.0): `POST /matches/{id}/forfeit` ya no exige cero rounds y suma `win_method`
  (`withdrawal` por defecto, o `disqualification` de la mesa). Con rounds cargados el combate queda `finished` (perdió
  peleando) y los rounds se conservan; `DELETE` lo deshace, salvo que los rounds ya den la victoria por puntos a un lado (`409`, pasa tras una corrección). `forfeited_athlete_id` aparece también en un `finished` por abandono con rounds. El motivo de la victoria (`win_method`) ya se llena: `points`
  en el round que decide el combate. Se guarda quién cargó cada round y cada retiro (`recorded_by`, `result_recorded_by`; la API todavía no los devuelve).

### Migración
- `b2d7f4a91c38` crea `areas` (con las 2 áreas por defecto en cada torneo sin iniciar: `draft`, `registration_open` o
  `weigh_in`; los ya iniciados o `finished` quedan sin áreas porque no tienen cola), suma `area_id` a
  `categories`, `matches_start_at` y `match_duration_minutes` a `tournaments`, y a `matches` el área, el número en la
  cola, la fase, las marcas de inspección y la hora real de fin. Todo aditivo.
- `c6a1f3e9d482` crea `team_users`, `team_user_roles` y `match_corrections`; suma `correction_window_minutes` (30) a
  `tournaments`, `win_method` y `result_recorded_by` a `matches`, `recorded_by` a `round_scores` y la entrega de
  premiación (`award_delivered_at`, `award_delivered_by`) a `registrations`. Completa `win_method` de lo ya cargado:
  `points` en los `finished` y `withdrawal` en los `walkover` por retiro. Todo aditivo.

### Changed
- Una ruta que no existe responde `404` «No existe esa ruta» y un método que la ruta no acepta, `405` «Esta ruta no
  acepta DELETE; acepta POST» (antes «Not Found» y «Method Not Allowed», de FastAPI). Los códigos y la cabecera `Allow`
  no cambian, y los `404` de un id que no existe siguen con su texto («Club no encontrado»).
- Los `422` de formato traen `msg` en español («Falta este campo», «Puede tener hasta 120 caracteres», «Tiene que ser 250 o
  menos») y los de las reglas propias sin el prefijo «Value error,» («El CI debe tener de 5 a 9 dígitos…»). `loc`,
  `type`, `input` y `ctx` no cambian; quien decide por `type` no tiene que tocar nada.
- Cambio de comportamiento de `PATCH /api/v1/athletes/{id}` y `/account/athletes/{id}` con `confirm_withdrawal=true`
  (con inscripciones abiertas, y para el admin también en pesaje): confirmar ya no borra la inscripción si el atleta
  encaja en otra categoría del torneo; la inscripción pasa sola a ella (pesaje `pending` sin pesos, `not_required` en
  Festival; si hay más de una, la que no es Festival de menor id) y solo se retira si no encaja en ninguna. La
  respuesta trae `moved_registrations` y `withdrawn_category_ids` (campos nuevos, aditivos).
- `PATCH /api/v1/tournaments/{id}`: con atletas inscritos, la fecha del torneo no puede pasar a otro año (`409`). La
  edad se cuenta por el año del torneo y el cambio dejaba a los inscritos fuera de su división de edad.
- `PUT /registrations/{id}/poomsae-score` repetido con el mismo puntaje (reintento de la mesa con mala señal) responde
  `200` con el puntaje ya cargado, sin cambiar `recorded_by` ni `recorded_at` (no reinicia el plazo de corrección). Un
  puntaje distinto sigue dando `409` «El competidor ya tiene puntaje: lo corrige el admin».
- `DELETE /registrations/{id}/poomsae-absence` sobre un competidor sin marca (reintento de la mesa, o la marca ya la quitó
  otro) responde `204` en vez de `409` «El competidor no está marcado ausente». Con el torneo fuera de `in_progress` sigue
  el `409`; una inscripción de combate, `422`.

### Fixed
- Correos de cierre con Brevo caído: si Brevo no respondía (sin red, `429` o `5xx`), cada vuelta del vigilante gastaba
  un intento de todos los correos pendientes y en 5 minutos la bandeja entera quedaba `failed`. Ahora la vuelta se
  corta en el primer correo (que suma su intento) y el resto sigue `pending` sin gastar intentos. Un error propio del
  correo (otro `4xx`) sigue sin frenar a los demás. Sin cambio en la API.
- Documentación de medallas por retiro: `/docs` de `POST /matches/{id}/forfeit` decía que quien se retira en una
  semifinal no lleva bronce, y `docs/API.md` (Podios) que nunca lleva medalla quien se retiró antes de la final. Las dos
  contradecían lo que la API calcula desde la 0.10.0 y no cambia: se retira en semifinal y lleva bronce si nadie perdió
  peleando una semifinal, o plata si se retiró ante el campeón y la final fue un walkover automático; antes de la
  semifinal no lleva medalla. `docs/API.md` (Errores) explica que «sin los dos atletas» da `400` al cargar un round y
  `409` al registrar un retiro o llamar el combate (sin cambio de códigos).
- Si Brevo devolvía la clave en el `message` de su error, la clave quedaba en `last_error` (visible en `GET .../outbox`) y
  en el log; ahora se reemplaza por «[clave oculta]» antes de guardar el error.
- Nombres vacíos o con espacios alrededor: crear o editar un club, atleta (también desde la cuenta), torneo (nombre y
  lugar) o llave de exhibición con `""` o solo espacios (área: solo espacios) respondía `201` y dejaba el nombre en
  blanco; ahora da
  `422` «No puede quedar vacío». Los espacios del principio y del final se recortan antes de guardar, así un club
  «Dojang Central » ya no se crea al lado de «Dojang Central» (da el `409` de nombre repetido) y el ranking no se
  parte en dos clubes. Los datos ya guardados no cambian.
- Dos altas de atleta a la vez desde la misma cuenta ya no pasan el tope de 200 por cuenta: cada alta espera a la otra
  para contar, y la que sobra recibe el mismo `422` «Una cuenta puede tener hasta 200 atletas».
- Un pesaje cargado mientras corre `start` podía responder `200` y quedar igual en `no_show` (o un `failed_first`
  resuelto quedar `disqualified`): `start` lo pisaba. Ahora el pesaje espera a que termine `start` y responde el `409` de
  torneo fuera de pesaje, o entra antes y `start` lo respeta.
- Dos altas o cambios simultáneos con el mismo nombre de club o el mismo CI de atleta daban `500` en el segundo; ahora dan el
  mismo `409` que da el caso sin carrera («Ya existe un club con ese nombre», «Ya existe un atleta con ese CI»).
- El mismo request enviado varias veces a la vez (doble clic, reintento) ya no responde `500` ni se aplica dos veces:
  `start`, `finish`, `open-registration`, `close-registration`, editar el torneo o su estructura de categorías, la exhibición, borrar una inscripción, el pesaje, la inscripción, la carga de un round y el
  retiro (`forfeit` y deshacerlo) responden `2xx` una sola vez y `409` las demás. Antes, `start` repetido respondía `500` y el pesaje o `finish` se
  aceptaban más de una vez.

## [0.10.0] - 2026-11-30

Podios, ranking de clubes y llaves de exhibición. Aditivo, salvo que en el OpenAPI el `category_id` de `BracketRead` pasa a `int | null`.

### Added
- `GET /api/v1/tournaments/{id}/podiums`: podio (oro, plata y un bronce) de cada categoría que no es Festival, público desde `in_progress`; `without_fight` marca al campeón sin pelea (el único inscrito habilitado, o el campeón de una llave cuyas victorias fueron todas pases directos o walkovers automáticos; ganar por el retiro del rival no lo es). La plata es quien perdió la final; si el rival se retiró en la final, el que se retiró conserva la plata; si no llegó rival, quien perdió con el campeón en su semifinal (peleando o por retiro). El bronce es uno: quien perdió peleando con el campeón en su semifinal o, si no, quien perdió la otra; si nadie perdió peleando una semifinal, quien se retiró en una; los descalificados no llevan medalla.
- `GET /api/v1/tournaments/{id}/ranking`: ranking de clubes (puntos, oros, platas, bronces, sin pelea y niños de Festival), público desde `in_progress` y calculado al pedirlo. El campeón de una llave suma `points_gold` aunque sea «sin pelea» por descalificados; solo el único inscrito de una categoría sin llave suma `points_without_fight`. Los puntos viven en el torneo (`points_gold`, `points_silver`, `points_bronze`, `points_without_fight`, `points_festival`; 7, 3, 1, 1 y 7 por defecto): salen en `Tournament` y se editan con `PATCH` solo en `draft` (`409` en otro estado).
- Llaves de exhibición entre campeones sin pelea: `GET /api/v1/tournaments/{id}/exhibition-candidates`, `POST` y `GET /api/v1/tournaments/{id}/exhibition-brackets`, y `GET`/`DELETE /api/v1/exhibition-brackets/{id}`. Se juegan con `/matches/{id}/rounds` (2 rounds) y no cambian podios ni ranking. `finish` las exige terminadas.
- `POST /api/v1/matches/{id}/forfeit` (`{"athlete_id": ...}`): el atleta no se presenta a su combate. El combate pasa a `walkover`, gana el otro y avanza; `DELETE` en la misma ruta lo deshace. `MatchRead` suma `forfeited_athlete_id` (el ausente; nulo en un `walkover` automático). El retiro en la final conserva la plata, el retiro en una semifinal da bronce solo si nadie perdió peleando una semifinal, y un campeón que ganó por el retiro de su rival no es «sin pelea».
- `BracketRead` suma `tournament_id` y `name`; `category_id` pasa a ser nulo en las llaves de exhibición (en el OpenAPI cambia el tipo a `int | null`; las llaves de categoría siempre lo traen).

### Changed
- El `409` de `/podiums` antes de empezar el torneo dice ahora «Los resultados se conocen desde que empieza el torneo».

### Migración
- `c3e8a1d47f92` agrega las cinco columnas de puntos a `tournaments` (`NOT NULL` con valor por defecto).
- `d4b7e2a9c561` agrega `tournament_id` (completado desde la categoría) y `name` a `brackets` y deja `category_id` opcional. Su downgrade borra las llaves de exhibición.
- `e8f2b6c3a047` agrega `forfeited_athlete_id` (opcional, con FK a `athletes`) a `matches`.

## [0.9.0] - 2026-11-27

Cierra la 0.9.0: pesaje (bloque 2) y llaves al iniciar (bloque 3), sobre el ciclo nuevo de la 0.9.0-alpha.1.

### Changed (incompatible)
- `POST /api/v1/tournaments/{id}/start` sortea todas las llaves (salvo Festival, que no tiene llave) y
  `POST /api/v1/categories/{id}/bracket` ya no existe (`405`): la llave se lee con `GET`.
- `start` cierra el pesaje (ver Added): quien no se pesó queda `no_show` y pierde sin pelear. Un frontend que todavía
  no pesa a nadie deja a todos descalificados: antes de iniciar hay que pesar a cada inscrito.
- `status` de un combate suma `walkover` y `no_contest` (ver Added): un `no_contest` es final y no tiene `winner_id`.
- `POST /api/v1/matches/{id}/rounds` en un combate `bye` responde `409` (antes `400`).

### Added
- `is_festival` en las categorías (solo lectura). Festival no impide finalizar el torneo.
- **Pesaje oficial en la inscripción** (solo con el torneo en `weigh_in`, sin tolerancia): las inscripciones suman
  `weigh_in_status`, `first_weight_kg` y `second_weight_kg`; el `weight_kg` del atleta queda como peso declarado.
  `POST /api/v1/registrations/{id}/weigh-in` carga el primer o el segundo peso; si el primero no entra, el admin
  elige `POST .../second-weigh-in` o `POST .../disqualify`; `DELETE .../weigh-in` borra el pesaje para corregir un
  error. Festival no se pesa (`not_required`).
- `POST /api/v1/tournaments/{id}/start` cierra el pesaje: las inscripciones en `pending` pasan a `no_show` y las que
  quedaron en `failed_first` o `second_allowed`, a `disqualified`. La respuesta suma `not_weighed_in` (los que
  quedaron en `no_show` con este inicio).
- `GET /api/v1/categories/{id}/registrants` suma `weigh_in_status` (nunca los kilos); `failed_first` y
  `second_allowed` se ven como `pending` hasta que haya resultado.
- **Descalificados en la llave:** los combates suman los estados `walkover` (ganado sin pelear: un lado está
  descalificado, o su rival viene de un combate sin ganador; el ganador avanza) y `no_contest` (sin combate: los dos
  lados descalificados; no hay ganador y nadie avanza). Los combates suman `athlete_red_disqualified` y
  `athlete_blue_disqualified`. `POST .../rounds` responde `409` en un combate `bye`, `walkover` o `no_contest`.
- **Sorteo nuevo de la primera ronda:** separa a los del mismo club cuando se puede, da los pases directos a
  habilitados (primero a los de los clubes con más atletas) y empareja a cada descalificado con un habilitado; solo
  los que sobran se enfrentan entre sí. Si todos están descalificados, la categoría queda sin ganador.

### Migración
- `a7c2e41d9b35` agrega el estado y los pesos del pesaje a las inscripciones (las de Festival quedan `not_required`).
- `b8d4f2a65c17` agrega `walkover` y `no_contest` al enum de estados del combate (en Postgres, `ALTER TYPE`).

## [0.9.0-alpha.1] - 2026-11-27

Primera parte de la 0.9.0 (bloque 1 del BACKLOG): estados, fecha límite y visibilidad. El Pesaje (bloque 2) y las
llaves al iniciar (bloque 3) llegan en las siguientes.

### Changed (incompatible)
- **Ciclo nuevo del torneo:** `draft` (en preparación) → `registration_open` → `weigh_in` (pesaje) → `in_progress` →
  `finished`, un solo camino. `draft` ya no admite inscripciones: `POST` y `DELETE /api/v1/registrations` solo
  funcionan en `registration_open` (`409` en otro estado). `POST /tournaments/{id}/start` solo funciona desde
  `weigh_in`.
- **Visibilidad sin token:** las lecturas públicas aceptan token opcional. Sin token, los torneos en `draft` no
  aparecen (`GET /tournaments`, `GET /categories`) y su torneo, estructura, categorías, inscritos y llaves responden
  `404`; `GET /categories/{id}/registrants` responde `403` hasta el Pesaje, y el filtro `has_registrants` de
  `GET /categories` también (`403` salvo con un `tournament_id` ya en `weigh_in` o después). Un token inválido o
  vencido responde `401` también en estas lecturas.
- Editar un atleta que deja de encajar en su categoría: el retiro con `confirm_withdrawal` vale en
  `registration_open`, y el `409` sin salida vale en `weigh_in` además de `in_progress`.

### Added
- `registration_deadline` en los torneos: se fija con `PATCH /api/v1/tournaments/{id}` (ISO 8601 con zona horaria,
  futura y antes del día del torneo contado en UTC; se devuelve en UTC). Se puede mover mientras no venció; `null`
  solo en `draft`. Mientras no venció, tampoco se puede mover la fecha del torneo a ese día o antes (`422`).
- `POST /api/v1/tournaments/{id}/open-registration`: de `draft` a `registration_open`, con una fecha límite futura.
- `POST /api/v1/tournaments/{id}/close-registration`: el botón «Pasar a Pesaje»; cierra las inscripciones ya (la
  fecha límite pasa a ser ahora).
- `weigh_in` se calcula al leer: un torneo con inscripciones abiertas pasa solo a Pesaje cuando vence la fecha límite.

### Fixed
- `PATCH /api/v1/tournaments/{id}` con `null` en `name`, `date` o `location` respondía `500`; ahora `422`.

### Migración
- `f1a9d3b72c60` solo agrega `tournaments.registration_deadline` y los estados nuevos; no convierte datos. Un torneo
  `draft` que ya existía queda en preparación y sin fecha límite. Tras desplegar, `dev` se recarga con
  `scripts/reset_data.py dev --seed` (producción está vacía).

## [0.8.2] - 2026-11-26

### Removed
- **Sin categorías históricas:** todo torneo tiene estructura de categorías. `GET` y `PUT
  /api/v1/tournaments/{id}/category-structure` ya no responden `404` por un torneo sin estructura.
- La migración borra las columnas viejas (`athletes.belt_rank` y `categories.belt_group`) y vuelve obligatorios
  `athletes.grade` y `categories.age_division_id`. No se puede volver a la 0.8.1 o anterior sobre una base migrada.

## [0.8.1] - 2026-11-25

### Added
- **Nombre completo de la categoría:** `name` en cada categoría, listo para mostrar (por ejemplo
  `Principiantes · Cadete · Masculino · 37.1–41 kg`). Antes Principiantes y Novatos se veían idénticas.
- **Grupo de grado de la categoría:** `grade_group_id` y `grade_group_name`. Son nulos en Festival y en las categorías
  anteriores a la 0.8.0.
- **Filtros de `GET /api/v1/categories`:** `grade_group_id`, `gender` (`male` / `female`) y `has_registrants`
  (`true`: con inscritos; `false`: sin ninguno), combinables entre sí y con `tournament_id`. Con
  `has_registrants=true` se ocultan las categorías vacías.

### Changed
- El `detail` de los `409` que nombran categorías (`PATCH /api/v1/athletes/{id}` y
  `POST /api/v1/tournaments/{id}/finish`) usa el nombre completo (`name`).

### Removed
- **Incompatible — `belt_group`:** ya no sale en las categorías. Para mostrar la categoría usá `name` (o
  `grade_group_name`). En las categorías anteriores a la 0.8.0, que no tienen grupo, el cinturón (de color o negro)
  va dentro de `name`. La columna sigue en la base y se borra en la 1.0.0.

## [0.8.0] - 2026-11-24

### Added
- **Categorías en las que encaja un atleta:** `GET /api/v1/athletes/{id}/eligible-categories?tournament_id=` (requiere
  token) devuelve, ordenadas por id, las categorías de ese torneo que cumplen la misma regla que `POST /registrations`,
  sin mirar si ya está inscrito. Con la estructura de la Copa Diamante normalmente es una sola.
- **Atletas que encajan en una categoría:** `GET /api/v1/categories/{id}/eligible-athletes` (requiere token) devuelve,
  ordenados por nombre, los atletas que cumplen la misma regla que `POST /registrations`, incluidos los ya inscritos.
- **Estatura del atleta:** campo opcional `height_cm` (entero, 50 a 250 cm) al crear y editar atletas; en
  `PATCH`, `null` la borra. No se usa en ninguna regla de categorías y no sale en los endpoints públicos.
- **Estructura de categorías del torneo:** `GET /api/v1/tournaments/{id}/category-structure` (público) devuelve los
  grupos de grado, las divisiones de edad y las divisiones de peso del torneo. Todo torneo nuevo nace con la
  estructura de la Copa Diamante y con todas sus categorías ya creadas (grupo × género × edad × peso; 212 en total).
  Festival (hasta 9 años por año de nacimiento) está siempre y es una lista general por género, sin grupos de grado
  ni pesos.
- **Editar la estructura de categorías:** `PUT /api/v1/tournaments/{id}/category-structure` reemplaza de una vez
  los grupos de grado y las divisiones de edad y peso (Festival es fijo y no se envía), solo con el torneo en
  `draft`. Las categorías se recalculan: las que siguen correspondiendo conservan su id. Si la estructura no es
  válida responde `422` sin cambiar nada; con `validate_only=true` devuelve cómo quedaría sin guardar.
  Los torneos anteriores no tienen estructura (responde `404`) y sus categorías no cambian.

### Changed
- **Incompatible — pesos con un decimal como máximo:** `POST`/`PATCH /api/v1/athletes` (`weight_kg`) responden
  `422` si el peso tiene más de un decimal (`48.05`). Antes se aceptaba, y ese atleta no cabía en ninguna división de
  peso. Los datos ya guardados no cambian.
- **Incompatible — `POST /api/v1/registrations` revisa edad y grado:** en las categorías con estructura responde `422`
  si la edad del atleta (año del torneo menos año de nacimiento) no está entre `min_age` y `max_age`, o si su grado
  no pertenece al grupo de la categoría (un atleta sin grado no encaja en categorías con grupo). Antes solo se
  revisaban género y peso. Las categorías anteriores a la 0.8.0 siguen revisando solo género y peso.
  `PATCH /api/v1/athletes/{id}` aplica la misma regla de retiro (409 en torneo en curso, `confirm_withdrawal` en
  borrador) también al cambiar **grado** o **fecha de nacimiento**, no solo género o peso. El `detail` del 409 en
  torneo en curso cambió a «No se puede hacer este cambio: …».

### Removed
- **Incompatible — `POST /api/v1/categories`:** ya no existe (responde `405`). Las categorías salen solo de la
  estructura del torneo (`PUT /api/v1/tournaments/{id}/category-structure`). Las categorías de torneos anteriores
  se siguen leyendo igual.

### Fixed
- **CORS permite `PUT`:** desde un navegador, `PUT /api/v1/tournaments/{id}/category-structure` fallaba en el
  *preflight* (`400`) aunque el origen estuviera autorizado.
- **`Infinity` o `NaN` en un número del body** responden `422` en toda la API. Antes un peso `Infinity` se guardaba y
  hacía fallar con `500` cada lectura de ese atleta o categoría.
- **Ids de la ruta y de los filtros fuera del rango de `int4`** (`/clubs/{id}`, `?tournament_id=`, `?category_id=`…)
  responden `422` en vez de `500` en Postgres. Los ids dentro del rango que no existen siguen dando `404`.
- **Textos y números que no caben en la base** responden `422` en vez de `500`: nombres de club y atleta (hasta 120
  caracteres), nombre y lugar del torneo (150), y los enteros de rounds e ids del body
  (hasta 2.147.483.647). El límite de cada texto sale como `maxLength` en `/docs`.

## [0.7.0] - 2026-11-15

### Removed
- **Solo queda la API:** se eliminaron el panel admin y las páginas públicas en HTML (y su login por sesión).
  La interfaz es el frontend externo. `/` redirige a `/docs`. La API no cambia.

### Changed
- **Incompatible — importante para quien use la API:** los atletas tienen un **grado** fijo (`grade`: `kup_10` …
  `kup_1` y `dan`) en lugar del cinturón en texto libre. `POST /api/v1/athletes` exige `grade` (sin él, o con un
  valor que no está en la lista, responde `422`); `PATCH` lo acepta para cambiarlo. `belt_rank` deja de existir en
  la API: ya no se devuelve, y si se envía se ignora. A los atletas que ya existían se les asignó un grado al azar.

### Fixed
- **CORS permite `DELETE`:** desde el navegador, un frontend en otro dominio no podía retirar inscripciones
  (`DELETE /api/v1/registrations/{id}`, agregado en la 0.6.0): el navegador bloqueaba la llamada.
- `GET /api/v1/categories` y `GET /api/v1/registrations` devuelven siempre el mismo orden (el de creación). Antes
  no tenían orden y en Postgres podía cambiar entre una llamada y otra.

## [0.6.0] - 2026-11-12

### Added
- **Retirar a un atleta de una categoría:** `DELETE /api/v1/registrations/{id}` (responde `204`) y un botón
  «Retirar» con confirmación en cada fila de inscritos del admin. Solo con el torneo en `draft`; después
  responde `409` y el botón no aparece.
- `GET /api/v1/registrations` acepta el filtro `tournament_id` (todas las inscripciones de un torneo), combinable
  con `category_id`. Es un agregado: sin filtros sigue devolviendo todas.

### Changed
- **Incompatible — importante para quien use la API:** el estado de un torneo ya no se cambia con
  `PATCH /api/v1/tournaments/{id}` (enviar `status` ahora responde `422`). Se usan dos acciones:
  `POST /api/v1/tournaments/{id}/start` (de `draft` a `in_progress`) y `POST /api/v1/tournaments/{id}/finish`
  (de `in_progress` a `finished`, solo si no quedan combates por jugar). El estado no vuelve atrás: repetir
  una acción o saltar un paso responde `409`.
- **Incompatible — importante para quien use la API:** `POST /api/v1/matches/{id}/rounds` vuelve a exigir
  `round_number`, que tiene que ser el siguiente al último round guardado; si no, responde `409` sin guardar
  nada. Evita que un reenvío (la respuesta se perdió por mala señal) quede guardado como el round siguiente y
  cierre el combate con un ganador equivocado.
- **Importante para quien use la API:** las categorías y las inscripciones solo se crean mientras el torneo
  está en `draft`; con el torneo ya iniciado, `POST /api/v1/categories` y `POST /api/v1/registrations`
  responden `409`. Con esto, al pasar a «en curso» se cierra la preparación del torneo.
- En el admin, cuando el torneo ya empezó, los formularios de crear categoría e inscribir atleta se
  reemplazan por un aviso. El selector de estado se reemplaza por un solo botón según el estado
  («Cerrar inscripciones e iniciar torneo» o «Finalizar torneo»), con confirmación que avisa que es irreversible.
- **Importante para quien use la API:** las llaves (`POST /api/v1/categories/{id}/bracket`) y los resultados
  (`POST /api/v1/matches/{id}/rounds`) solo se aceptan con el torneo en curso; con el torneo en `draft` o
  `finished` responden `409`. Hay que iniciar el torneo antes de sortear.
- En el admin, con el torneo todavía en borrador, el botón «Generar llave» se reemplaza por un aviso.
- En la página pública de una categoría sin llave (con inscripciones abiertas, o en curso antes del sorteo)
  se muestra la lista de inscritos: solo nombre y club.
- **Nuevo en la API:** `GET /api/v1/categories/{id}/registrants`, público, con los inscritos de la categoría
  (solo `athlete_id`, `name` y `club`), y el campo `has_bracket` en las categorías para saber si mostrar la
  llave o la lista de inscritos. Son agregados: no rompen nada.
- En las llaves, del sitio público y del admin, el club de cada atleta aparece entre paréntesis junto a su
  nombre. La API sigue devolviendo solo el nombre.
- El estado `draft` se muestra como «Inscripciones abiertas» en lugar de «Borrador» (solo el texto; el valor
  `draft` de la API no cambia).

## [0.5.0] - 2026-10-26

### Added
- El admin **pide confirmación antes de guardar**: crear club, atleta, torneo o categoría, inscribir un
  atleta, generar una llave, cargar un round, guardar cambios de un atleta o un club, cambiar el estado
  del torneo y cerrar sesión abren una ventana con los datos que se van a enviar. La de los rounds avisa
  que no se pueden editar después.

### Changed
- **Importante para quien use la API:** `POST /api/v1/matches/{id}/rounds` ya no recibe `round_number`,
  solo `red_points` y `blue_points`. El servidor numera los rounds (1, 2, 3…) en el orden en que se
  cargan y devuelve el número asignado; un `round_number` enviado se ignora. Desaparece el error por
  round repetido.
- En el admin, el formulario de resultados muestra el número del round como texto fijo en vez de un
  campo editable.
- Si un formulario del admin falla (por ejemplo, un CI repetido), se vuelve a mostrar con todo lo que se
  había escrito en vez de vaciarse.

## [0.4.0] - 2026-10-25

### Added
- Cada atleta puede tener un **CI** (cédula de identidad), opcional porque hay niños que todavía no
  tienen. Si se informa es único y de 5 a 9 dígitos con, si corresponde, un complemento de 2 caracteres
  separado por guion (`1234567` o `1234567-1A`), sin lugar de expedición. Se guarda sin espacios y en
  mayúsculas. Un CI repetido responde `409`. Está en `POST /api/v1/athletes`, en las respuestas de
  atletas e inscripciones (`null` si no tiene) y en el formulario del admin. Migración
  `a4f1c2e8b7d3`: agrega la columna; los atletas ya cargados quedan sin CI.
- **Editar atletas**: `PATCH /api/v1/athletes/{id}` y botón "Editar" en el admin. Solo cambian los campos
  que se envían; `ci` con `null` o vacío lo borra, y el atleta puede cambiar de club. Reglas cuando el
  cambio de **género o peso** afecta inscripciones: en un torneo **en curso** se rechaza (`409`) si deja de
  cumplir las reglas de la categoría (si sigue encajando, se guarda); en un torneo **en borrador**, si deja
  de cumplirlas hay que confirmar (`?confirm_withdrawal=true`; en el admin, botón "Confirmar y retirar") y
  se lo retira de ella; en un torneo **finalizado** se permite y la inscripción queda como estaba.
- **Buscar atletas** por nombre o CI: `GET /api/v1/athletes?q=texto` y cuadro de búsqueda en la lista del
  admin. Busca el texto dentro del nombre o del CI sin distinguir mayúsculas ni tildes (`perez` encuentra a
  `Pérez`); sin `q` devuelve todos, como antes.
- **Editar clubes**: `PATCH /api/v1/clubs/{id}` y botón "Editar" en el admin (el nombre sigue siendo único).

### Changed
- Con `APP_ENV=production` o `staging`, un `SECRET_KEY` de menos de 32 bytes ahora impide arrancar la
  app (antes solo se avisaba en los logs).

## [0.3.0] - 2026-10-22

### Added
- CORS configurable con la variable `CORS_ORIGINS` (lista de orígenes separados por comas): permite
  que un frontend en otro dominio lea la API desde el navegador. Sin definirla no se permite ningún
  origen. Con `APP_ENV=production` la app se niega a arrancar si contiene `*`. Sin cookies: el token
  viaja en la cabecera `Authorization`.
- `APP_ENV=staging`, para el servicio de pruebas (`dev`): exige las mismas credenciales propias que
  `production`, pero sí permite `CORS_ORIGINS=*`.
- Documentación de la API en español en `/docs`, `/redoc` y `/openapi.json`: descripción general
  (autenticación, errores, advertencias), grupos con su explicación, y para cada endpoint un resumen,
  una descripción y los errores que puede devolver (`401`, `404`, `409`…). Cada campo y cada enum
  explican su significado. Un test falla si una operación o un campo quedan sin documentar.
- `docs/API.md`: guía para quien consume la API (cómo leer una llave, flujo de ejemplo con `curl`).

### Changed
- `/docs` ya no muestra las páginas HTML del admin y de la parte pública: solo la API y `/health`.
- Los grupos (`tags`) pasan a español: Autenticación, Torneos, Categorías, Clubes, Atletas,
  Inscripciones, Llaves, Combates y Sistema. **Importante para quien genere un cliente:** muchos
  generadores los usan para nombrar clases.
- Los `operationId` pasan a ser el nombre de la función (`create_club`, `list_tournaments`…) en vez de
  `create_club_api_v1_clubs_post`. Quien ya hubiera generado un cliente verá cambiar los nombres de
  sus métodos.
- El formulario de `POST /api/v1/auth/login` declara solo `username` y `password` (antes mostraba
  además `grant_type`, `scope`, `client_id` y `client_secret`, que no se usaban). El botón
  **Authorize** de Swagger sigue funcionando igual.
- El título de `/docs` muestra la versión leída de `app/version.py`.

## [0.2.0] - 2026-10-15

La API deja de estar abierta: cualquiera que abriera `/docs` podía crear y modificar datos.
Incluye también tres mejoras del admin. **Cambio incompatible** para quien escribiera sin token.

### Added
- `POST /api/v1/auth/login`: inicio de sesión de la API (formulario OAuth2 con el mismo usuario y
  clave del admin) que devuelve un JWT HS256 de 8 horas. En `/docs` aparece el botón
  **Authorize**. Nueva dependencia: `PyJWT`.
- Con `APP_ENV=production`, la app escribe en los logs al arrancar un aviso si `SECRET_KEY` mide
  menos de 32 bytes (`SECRET_KEY tiene N bytes; se recomiendan 32 o más`). Nunca imprime el valor
  de la clave y no impide el arranque.

### Security
- **Cambio incompatible:** todos los `POST` y `PATCH` de `/api/v1` exigen
  `Authorization: Bearer <token>`; sin token responden `401`. Antes cualquiera que abriera
  `/docs` podía crear y modificar datos.
- Privacidad: `GET /api/v1/athletes`, `GET /api/v1/athletes/{id}` y `GET /api/v1/registrations`
  también exigen token (devuelven fecha de nacimiento y peso, y hay menores). Siguen públicos
  los torneos, categorías, clubes, llaves y combates.
- La comparación de credenciales usa tiempo constante (`secrets.compare_digest`) y vive en un
  solo lugar, compartido por el login de la API y el del admin web. El admin web no cambia.
- Un test recorre el esquema OpenAPI y falla si un endpoint nuevo queda sin protección sin estar
  en la lista explícita de endpoints públicos.

### Removed
- La carpeta `http/` (archivos `.http` de REST Client): `pytest`, Swagger con **Authorize** y la
  colección que se importa desde `/openapi.json` los reemplazan, y cada endpoint nuevo exigía
  mantenerlos a mano sin que nada los verificara.

### Changed
- Admin: el selector de "Inscribir atleta" ya no ofrece a los atletas inscritos en esa
  categoría, ni a los inscritos en otra categoría del mismo torneo (antes aparecían todos y
  elegir uno daba un error 409). Si no queda nadie, se muestra un mensaje en vez del
  formulario.
- Admin: botón "Torneos" en la barra de navegación, a la izquierda de "Clubes" y "Atletas"
  (antes solo se llegaba al listado de torneos por el título).
- El estado del torneo se distingue por color en la lista pública y en el dashboard del
  admin: "Borrador" gris, "En curso" azul y "Finalizado" verde (antes los tres eran grises).

## [0.1.0] - 2026-10-04

Primera versión etiquetada: el sistema completo de las fases 0 a 8, en producción en
https://taekwondo-tournament-manager.onrender.com.

### Added
- Modelo de datos (clubes, atletas, torneos, categorías, inscripciones, llaves, combates y
  rounds) con migraciones de Alembic. SQLite en desarrollo, PostgreSQL en producción.
- API REST bajo `/api/v1/...` con validaciones de negocio: género y peso de la categoría, sin
  doble inscripción, un atleta por torneo.
- Generación aleatoria de llaves de eliminación simple, con pases directos (byes) repartidos.
- Carga de resultados round por round, con avance automático del ganador a la siguiente ronda.
- Pantalla pública (`/`) con torneos, categorías y llaves, y panel de administración
  (`/admin`) con login por sesión. Todo el texto visible en español.
- Docker y `docker compose` con Postgres local; despliegue en Render (Docker) + Neon.
- Bloqueo de arranque en producción (`APP_ENV=production`) si `SECRET_KEY` o `ADMIN_PASSWORD`
  siguen con su valor por defecto.
- Número de versión visible en la esquina de cada página y en `/health`.

### Fixed
- `pool_pre_ping=True` en la conexión a la base de datos: Neon suspende el cómputo por
  inactividad y la primera conexión tras un rato inactivo pudo fallar con un error 500.

[Unreleased]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.10.0...HEAD
[0.10.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.9.0-alpha.1...v0.9.0
[0.9.0-alpha.1]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.8.2...v0.9.0-alpha.1
[0.8.2]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.7.0...v0.8.0
[0.7.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/pacha2880/taekwondo-tournament-manager/releases/tag/v0.1.0
