# Guía para consumir la API

**`/docs`** (o `/redoc`) dice qué hace cada endpoint, cada campo, su rol y sus errores; `/openapi.json` sirve para generar un
cliente o importar en Postman. Esta guía cuenta solo lo que cruza varios endpoints: el orden de las cosas y cómo leerlas.

- Para probar: `https://taekwondo-tournament-manager-dev.onrender.com`. Producción:
  `https://taekwondo-tournament-manager.onrender.com`. `GET /health` dice la versión desplegada.
- El servidor gratis se duerme a los 15 minutos: **el primer request puede tardar 30-50 segundos.**
- En `0.x` puede haber cambios incompatibles: se avisan antes y quedan en el [`CHANGELOG`](../CHANGELOG.md).

## Acceso

| Quién | Cómo obtiene el token | Dónde sirve |
|---|---|---|
| Admin y equipo del evento | `POST /auth/login` (formulario); dura 8 horas, sin renovación | todo, según su rol |
| Instructores, padres y atletas | Firebase en el frontend (`user.getIdToken()`) | solo `/api/v1/account` |

Va en `Authorization: Bearer <token>`; no hay cookies. Con un `401`, iniciar sesión de nuevo (o `getIdToken(true)` en una
cuenta). Desde un navegador, el origen del frontend tiene que estar en `CORS_ORIGINS` del servidor.

**Sin token** se leen torneos, categorías, clubes, llaves, combates, inscritos, podios, ranking, áreas, colas y la
pantalla en vivo, siempre sin CI, fecha de nacimiento, peso ni estatura. Dos cosas no se ven: un torneo en `draft` (`404`) y los
inscritos antes del Pesaje (`403`, también el filtro `has_registrants`). Un token vencido da `401` también en las lecturas
públicas; uno de otro rol o de una cuenta se trata ahí como si no hubiera token.

### Roles del equipo

El admin puede todo; con varios roles vale la unión. Lo que no está en la tabla es solo del admin. `GET /auth/me` devuelve
los roles, para saber qué pantallas mostrar. Un cambio de roles vale desde el siguiente request.

| Endpoint | Mesa de control | Inspector | Pesaje | Premiación |
|---|---|---|---|---|
| `POST` y `DELETE /matches/{id}/call` | sí | | | |
| `POST /matches/{id}/rounds`, `POST` y `DELETE /matches/{id}/forfeit` | sí | | | |
| `PUT /registrations/{id}/poomsae-score` | sí | | | |
| `PUT` y `DELETE /registrations/{id}/poomsae-absence` | sí | | | |
| `PUT /matches/{id}/inspection` | | sí | | |
| `GET /registrations` | | | sí | |
| `POST` y `DELETE /registrations/{id}/weigh-in`, `POST .../second-weigh-in` y `.../disqualify` | | | sí | |
| `GET /tournaments/{id}/awards`, `PUT` y `DELETE /registrations/{id}/award` | | | | sí |
| `GET /categories/{id}/scoresheet` | sí | | | sí |

### Cuentas

1. El frontend registra e inicia sesión con Firebase (correo y contraseña), en el mismo proyecto que el servidor.
2. El primer `GET /account` crea la cuenta. El correo tiene que estar verificado (`403` si no). Un `503` es que no se
   pudieron bajar las claves de Google: reintentar.
3. La cuenta carga sus atletas, los inscribe y los retira mientras las inscripciones están abiertas, sin aprobación. Lo
   ajeno responde `404`, como si no existiera.
4. Un atleta se guarda con su CI o con `has_no_ci: true` (`422` si no). Con un CI que ya existe, `409`: el organizador lo vincula (`PUT /athletes/{id}/account`). `similar_athlete_ids` es solo un
   aviso de posible duplicado; el atleta ya se guardó.

## Ciclo del torneo

Solo avanza, con una acción por paso; repetirla o saltarse un paso da `409`.

| Estado | Se entra con | Qué se puede |
|---|---|---|
| `draft` | `POST /tournaments` | Editar la estructura de categorías, los puntos y los plazos; fijar `registration_deadline` |
| `registration_open` | `POST .../open-registration` (exige fecha límite futura) | Inscribir y retirar; mover la fecha límite |
| `weigh_in` | solo, al vencer la fecha límite, o `POST .../close-registration` | Pesar; el admin todavía corrige inscripciones |
| `in_progress` | `POST .../start` | Combates, puntajes, correcciones, premiación |
| `finished` | `POST .../finish` (exige todo jugado) | Resultados definitivos; la premiación se sigue marcando |

- Fechas y horas se envían en ISO 8601 **con zona** (`2027-03-01T23:59:00-04:00`) y vuelven en UTC.
- La fecha límite cae antes del día del torneo contado en UTC: en Bolivia, hasta las 19:59 de la víspera.
- `start` cierra el pesaje, sortea las llaves y arma las colas. Su respuesta trae `not_weighed_in`: los que no se pesaron.
- La vista pública no debería mostrar torneos en `draft` ni inscritos antes del Pesaje, aunque haya sesión de admin.

## Categorías

Salen de la estructura del torneo (`GET` y `PUT /tournaments/{id}/category-structure`): grupo de grado × género × edad ×
peso. No se crean a mano.

- Mostrar `name`, que ya viene completo (`Principiantes · Cadete · Masculino · 37.1–41 kg`).
- La edad es año del torneo menos año de nacimiento. Los límites de peso son superiores: `[48, 55]` da «Hasta 48»,
  «48.1–55» y «Más de 55». Todo peso admite un decimal como máximo, y el de una persona es mayor
  que 0 y hasta 300 kg (`422`).
- **Festival** (`is_festival`): hasta 9 años, una lista por género, sin grado, peso ni llave.
- **Poomsae** (`discipline: "poomsae"`): por grupo, edad y género, sin peso ni llave. `GET /categories` mezcla las dos
  modalidades: filtrar con `discipline`.
- En el `PUT` va la estructura entera, sin Festival: lo que lleva `id` se conserva, lo que no se crea y lo que falta se
  borra. `?validate_only=true` devuelve la vista previa sin guardar.

Para una vista pública alcanzan tres llamadas: `GET /tournaments`, `GET /categories?tournament_id=` y, según `has_bracket`,
`GET /categories/{id}/bracket` o `GET /categories/{id}/registrants`. Las listas no se paginan.

## Inscripción y pesaje

- Un atleta va a lo sumo a una categoría de combate y a una de poomsae por torneo. Para elegir: `.../eligible-categories` de
  un atleta o `.../eligible-athletes` de una categoría.
- **Editar a un atleta** de modo que ya no encaje da `409` con las categorías afectadas. Repetir con
  `?confirm_withdrawal=true` lo guarda y su inscripción pasa sola a la categoría donde encaja (`moved_registrations`) o, si no
  hay, se retira (`withdrawn_category_ids`). Si la petición confirmada vuelve a dar `409`, el cambio no es posible: el
  torneo está en curso, o en pesaje y lo pide una cuenta.
- **Pesaje:** `POST /registrations/{id}/weigh-in`. Que no entre no es un error: responde `200` y `weigh_in_status` lo dice.

```text
pending ── entra ──▶ cleared
   └── no entra ──▶ failed_first ── second-weigh-in ──▶ second_allowed ── weigh-in ──▶ cleared o disqualified
                          └── disqualify ──▶ disqualified
```

  `DELETE .../weigh-in` vuelve a `pending`. Festival y poomsae son `not_required`. En público, `failed_first` y
  `second_allowed` se ven como `pending`.

## Cómo leer una llave

`matches` trae todos los combates de todas las rondas en una lista plana.

1. Agrupar por `round_number` (1 es la primera ronda, la mayor es la final) y ordenar por `slot`.
2. El ganador pasa a `next_match_id`: desde un `slot` par al lado rojo y desde uno impar al azul. El combate `i` de una ronda
   recibe a los ganadores del `2i` y el `2i + 1` de la anterior.
3. Un lado en `null` en una ronda posterior todavía no se conoce.

| `status` | Qué pasó | Ganador |
|---|---|---|
| `pending` | Por pelear, o peleándose si `in_combat` es `true` | no |
| `finished` | Se peleó: puntos, o abandono o descalificación con rounds cargados | sí |
| `walkover` | Ganó sin pelear. Con `forfeited_athlete_id`, el rival se retiró; sin él, estaba descalificado o no había | sí |
| `bye` | Pase directo: un solo lado, que ya figura en la ronda siguiente | sí |
| `no_contest` | Los dos lados descalificados (o uno solo con pase directo): nadie avanza | no |

`athlete_red_disqualified` y `athlete_blue_disqualified` marcan a quien quedó fuera en el pesaje: está en la llave y no gana nada.

Al cargar un round se envía su `round_number`, que tiene que ser el siguiente. Si la respuesta se pierde, reenviar es seguro:
da `409` y no guarda dos veces; volver a pedir el combate. Un error se arregla con `DELETE .../forfeit` (un retiro) o, solo el
admin y dentro del plazo, con `POST .../corrections`.

Las **llaves de exhibición** se leen igual, con `category_id` nulo y `name` propio. Se arman entre los campeones sin pelea
(`GET /tournaments/{id}/exhibition-candidates`), se ganan con 2 rounds y no suman nada.

## Podio y ranking

Públicos desde `in_progress` (`409` antes) y se calculan al pedirlos: crecen con el torneo.

**Combate, con llave** (al terminar la final):

- **Oro:** quien gana la final. Si la final es `no_contest`, no hay medallas.
- **Plata:** quien perdió la final, peleando o por retiro. Si el rival del campeón no llegó (walkover automático), quien
  perdió con el campeón su semifinal, o nadie.
- **Bronce, uno solo:** quien perdió peleando con el campeón su semifinal, si no es ya la plata; si no, quien perdió
  peleando la otra. Si nadie perdió peleando una semifinal, quien se retiró en una.
- Nunca un descalificado en el pesaje ni quien se retiró antes de la semifinal.

**Un solo inscrito:** oro si pasó el pesaje.

**Poomsae:** los tres mejores puntajes cargados hasta el momento. Con un solo inscrito, la medalla que alcanza su puntaje según
los mínimos de su grupo (nulo no exige nada).

**`without_fight`:** el oro ganó sin ningún rival real: único inscrito, o todas sus victorias por pase directo o walkover
automático. Es quien puede ir a exhibición.

**Ranking de clubes:** cada medalla suma sus puntos del torneo (`points_gold`, `points_silver`, `points_bronze`: 7, 3 y 1), también
en poomsae. El único inscrito en combate suma `points_without_fight` (1) en vez de oro; el campeón de una llave suma siempre
oro. Cada niño de Festival suma `points_festival` (7). Cuenta el club con el que el atleta se inscribió en ese torneo, igual que en
podios, llaves, colas, inscritos y premiación; `athlete.club` de una inscripción es su club actual.

**Premiación** (`GET /tournaments/{id}/awards`): `place_min` y `place_max` son el lugar o el rango (5–8) desde que el
competidor queda eliminado. Los lugares 1 a 3 son siempre los del podio. El único inscrito de una categoría de poomsae que no
llega al mínimo de ninguna medalla no tiene lugar, y marcarle la entrega da `409`.

## Día del evento

- Cada categoría pelea entera en su área. La cola (`GET /areas/{id}/queue`) va por ronda y el admin la reordena. Poomsae y
  Festival no entran.
- `phase` va aparte de `status`: `pending` → `called` (llamado a la mesa de inspección) → `ready` (los dos lados inspeccionados;
  se cumple solo). Está peleando cuando `in_combat` es `true`. En un combate terminado, `phase` es `null`.
- `estimated_start_at` se calcula al leer. Es nula si el torneo no tiene `matches_start_at` o el combate terminó.
- **Pantalla en vivo:** `new EventSource(".../tournaments/{id}/live/stream")`. El evento `snapshot` reemplaza todo y `area`
  reemplaza el área con ese `id`. Reconecta solo. `GET .../live` trae la misma foto, con `ETag`. No hay marcador en vivo:
  los puntos llegan al cargar cada round.
- **«Mis combates»:** `GET /tournaments/{id}/athletes/{athlete_id}/matches` y `.../clubs/{club_id}/matches`, sin token.

**Poomsae en la mesa:** `PUT /registrations/{id}/poomsae-score` una vez por competidor (repetir el mismo puntaje es
seguro) o `PUT .../poomsae-absence` si no se presentó. Un empate da `422`: se carga el puntaje del desempate. `finish` espera
puntaje o ausencia de todos.

## Errores

`{"detail": "mensaje en español"}`, para mostrarlo tal cual.

| Código | Significa |
|---|---|
| `400` | Round de un combate que todavía no tiene a sus dos atletas (llamarlo o registrar un retiro da `409`: tratarlos igual) |
| `401` | Falta el token, es inválido o venció |
| `403` | Tu rol no puede, o todavía no es público |
| `404` | No existe, no es tuyo, o está en `draft` y no mandaste token |
| `405` | Método equivocado; el texto dice cuáles acepta |
| `409` | Choca con el estado actual o con otro dato (CI o nombre repetido, torneo en otro estado, plazo vencido) |
| `422` | No cumple una regla (`detail` es texto) o el formato (`detail` es una **lista** de `loc`, `msg` y `type`) |

En los `422` de formato, `msg` ya está en español para mostrarlo junto al campo que nombra `loc`; para decidir en código, usar
`type`. Los textos tienen `maxLength` en `/docs`; se guardan sin espacios alrededor y un nombre no puede quedar vacío.

## Valores de los enums

Viajan en inglés; para mostrarlos al usuario, esta es la traducción sugerida:

| Campo | Valor | Se muestra como |
|---|---|---|
| `status` de un torneo | `draft` / `registration_open` / `weigh_in` / `in_progress` / `finished` | En preparación / Inscripciones abiertas / Pesaje / En curso / Finalizado |
| `weigh_in_status` de una inscripción | `pending` / `failed_first` / `second_allowed` / `cleared` / `disqualified` / `no_show` / `not_required` | Sin pesar / No entró en el primer pesaje / Segundo pesaje habilitado / Habilitado / Descalificado / No se presentó / No se pesa (Festival y poomsae) |
| `status` de un combate | `pending` / `bye` / `finished` / `walkover` / `no_contest` | Pendiente / Pase directo / Finalizado / Ganado sin pelear (W.O., también por retiro) / Sin combate |
| `phase` de un combate | `pending` / `called` / `ready` | En cola / Llamado a inspección / Listo |
| `win_method` de un combate | `points` / `withdrawal` / `disqualification` | Por puntos / Por retiro / Por descalificación |
| `roles` de un usuario | `admin` / `control_table` / `inspector` / `weigh_in` / `awards` | Administrador / Mesa de control / Inspector / Pesaje / Premiación |
| `gender` | `male` / `female` | Masculino / Femenino |
| `grade` de un atleta | `kup_10` … `kup_1` / `dan` | 10mo Kup … 1er Kup / Dan |
| `discipline` | `sparring` / `poomsae` | Combate / Poomsae (formas) |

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
