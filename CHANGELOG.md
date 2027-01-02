# Changelog

Qué cambió para quien usa la API, por versión ([SemVer](https://semver.org/lang/es/); en `0.y.z` un minor puede ser
incompatible). La versión vive en [`app/version.py`](app/version.py) y se ve en `/health`. Lo anterior a la 0.10.0 está en
[el CHANGELOG del tag `v0.10.0`](https://github.com/pacha2880/taekwondo-tournament-manager/blob/v0.10.0/CHANGELOG.md).

## [Unreleased]

### Changed

Lo que un frontend de la 0.10.0 tiene que revisar:

- `GET /categories` y los `eligible-categories` incluyen ahora las categorías de poomsae; para ver solo combate, filtrar con
  `discipline=sparring`. Un torneo nuevo nace con 242 categorías (212 de combate, 30 de poomsae).
- `PATCH /athletes/{id}` con `confirm_withdrawal=true` ya no borra la inscripción si el atleta encaja en otra categoría de su
  modalidad: la mueve (`moved_registrations`) y solo la retira si no hay ninguna (`withdrawn_category_ids`).
- `POST /matches/{id}/forfeit` acepta combates con rounds cargados: quedan `finished`, así que `forfeited_athlete_id` ya no
  aparece solo en `walkover`.
- `PATCH /tournaments/{id}` no deja pasar la fecha a otro año si hay inscritos (`409`).
- `POST /tournaments/{id}/finish` exige también puntaje o ausencia de cada competidor de poomsae (`409`).
- Los nombres se guardan sin espacios alrededor y vacíos dan `422`: «Dojang Central » ya no crea un segundo club.
- Los mensajes de los `422` de formato y de las rutas o métodos que no existen (`404`, `405`) están en español; los códigos, `type`,
  `loc` y `ctx` no cambian.
- Crear un atleta sin CI, o borrárselo, pide declararlo con el campo nuevo `has_no_ci` en `true`; si no, `422` «Escribe el CI o
  marca que no tiene». Un formulario necesita la casilla «No tiene CI». Editar otros datos sin enviar `ci` no cambia.
- El peso de un atleta, declarado o de la balanza, tiene que ser mayor que 0 y hasta 300 kg (`422`).
- Dos clubes ya no pueden llamarse igual salvo por mayúsculas, tildes o espacios: `409` «Ya existe un club con ese nombre».
- Dos áreas de un torneo tampoco: `409` «Ya hay un área con ese nombre en el torneo». Las que ya estaban se quedan, y se les puede
  cambiar el color.
- Cambiar el club de un atleta ya no cambia un torneo finalizado, y desde el pesaje solo lo cambia en el torneo el admin. Podios,
  ranking, llaves, colas, inscritos y premiación muestran el club con el que compite en ese torneo. La forma de las respuestas no cambia.
- En la premiación, el único inscrito de una categoría de poomsae que no llega al mínimo de ninguna medalla ya no sale con lugar 1:
  `place_min` y `place_max` son nulos, y marcarle la entrega da `409` «No llegó al puntaje mínimo: no tiene lugar».
- Al borrar un área, la categoría que tiene asignada otra la conserva, aunque alguno de sus combates estuviera en la borrada.
- Deshacer un retiro cuando ya se borró el área del combate lo devuelve a una cola: justo antes de su combate siguiente, al final
  del área de su categoría o, sin ella, al final del área con menos carga. Antes quedaba pendiente y sin área.
- El `409` al pesar una inscripción que no se pesa dice «Esta inscripción no necesita pesaje», también en Festival.

### Added

- **Día del evento:** áreas (`/tournaments/{id}/areas`, `/areas/{id}`), área por categoría (`PUT .../category-areas`), cola con
  hora estimada (`GET` y `PUT /areas/{id}/queue`, `POST /matches/{id}/move`), llamado e inspección (`POST` y
  `DELETE /matches/{id}/call`, `PUT .../inspection`), pantalla en vivo (`GET .../live` y `.../live/stream`) y «Mis combates» de un
  atleta o un club. Todo torneo nace con dos áreas y `start` arma las colas. El torneo suma `matches_start_at` y
  `match_duration_minutes`; el combate, `area_id`, `queue_position`, `phase`, `in_combat`, `red_inspected`, `blue_inspected` y
  `finished_at`. Las llaves de exhibición aceptan `area_id`.
- **Equipo y roles:** `/team-users`, `GET /auth/me` y `roles` en la respuesta del login. Mesa de control, inspector, pesaje y
  premiación pueden solo lo suyo ([tabla](docs/API.md#roles-del-equipo)); el admin, todo.
- **Correcciones:** `POST` y `GET /matches/{id}/corrections` (admin, dentro de `correction_window_minutes`, con bitácora) y
  `win_method` en el combate. `forfeit` distingue retiro de descalificación de la mesa.
- **Premiación y acta:** `GET /tournaments/{id}/awards`, `PUT` y `DELETE /registrations/{id}/award` y
  `GET /categories/{id}/scoresheet`.
- **Cuentas con Firebase:** `/account` para que instructores, padres y atletas carguen e inscriban a sus atletas; `/accounts` y
  `/athletes/{id}/account` para el admin. Los atletas suman `account_id` y `similar_athlete_ids`; las inscripciones,
  `registered_by_account_id`. Necesita `FIREBASE_PROJECT_ID`.
- **Correos al cerrar inscripciones:** uno por cuenta con su lista y una copia al organizador, con su bandeja
  (`GET /tournaments/{id}/outbox`, `POST .../outbox/retry`). Necesita `BREVO_API_KEY` y `MAIL_FROM`; sin clave quedan retenidos.
- **El admin corrige hasta iniciar:** inscribe y retira también en `weigh_in`, y cambia de categoría con
  `PATCH /registrations/{id}`.
- **Poomsae:** categorías por grupo, edad y género; una inscripción de combate y una de poomsae por atleta; puntaje,
  correcciones y ausencia (`/registrations/{id}/poomsae-score`, `.../poomsae-absence`); `GET /categories/{id}/poomsae-ranking`; y sus
  medallas en podio, ranking y premiación. Cada grupo de grado suma `poomsae_min_gold`, `poomsae_min_silver` y
  `poomsae_min_bronze`.
- **Alertas para quien mantiene el servidor:** avisan solos los errores `500`, la clave de Brevo rechazada y el correo que agota
  sus intentos, y `POST /alerts/test` (admin) manda una de prueba. Necesita `ALERTS_URL` y `ALERTS_KEY`. No cambia nada para un
  frontend.

### Fixed

- El mismo request repetido a la vez (doble clic, reintento, dos mesas) ya no da `500` ni se aplica dos veces.
- Un pesaje cargado mientras corría `start` podía perderse.
- Muchos pedidos juntos, como los de la página de un torneo en curso con 58 llaves, ya no dejan al servidor sin responder 30 s
  ni terminan en `500`.

### Migraciones

Solo agregan, salvo el valor `poomsae` de `discipline`: para volver a la 0.10.0 sobre una base migrada hay que correr el
downgrade de `e3f9b1c7a254`, que borra las categorías de poomsae con sus inscripciones y puntajes.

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

[Unreleased]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.10.0...HEAD
[0.10.0]: https://github.com/pacha2880/taekwondo-tournament-manager/compare/v0.9.0...v0.10.0
