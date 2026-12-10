# Torneos de Taekwondo

Sistema de gestión de torneos de taekwondo: inscripción de atletas, generación aleatoria de
llaves (con byes cuando el número de inscritos no es potencia de 2), categorías por grupo de
grado, género, edad y peso que salen de la estructura de cada torneo, y carga de resultados de
combate por round/puntaje. Es solo una API JSON: la interfaz es un frontend externo.

Pensado para poder extenderse más adelante a otras disciplinas (formas/poomsae,
rompimiento) sin rehacer lo ya construido — ver [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Stack

- Python 3.10+, FastAPI, SQLAlchemy 2.0 + Alembic, Pydantic v2
- SQLite en desarrollo, PostgreSQL en producción (mismo código, cambia `DATABASE_URL`)
- pytest + httpx para tests
- Docker + docker-compose (a partir de la fase 7) para Postgres local y paridad con producción
- Despliegue: [Neon](https://neon.tech) (Postgres gratis) + [Render](https://render.com) (web service gratis)

## Cómo correr en local

Este proyecto se desarrolla dentro de **WSL** (Ubuntu). Desde una terminal de WSL, en la
carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

La API queda en `http://localhost:8000` y la documentación interactiva en
`http://localhost:8000/docs`. Esto usa SQLite (`dev.db`) — para correr contra Postgres en
local, ver la sección Docker más abajo.

## Docker (Postgres local, paridad con producción)

```bash
docker compose up --build
```

Levanta dos servicios: `db` (Postgres 16) y `app` (la API, corriendo las migraciones de
Alembic automáticamente al arrancar — ver `docker-entrypoint.sh`). Queda en
`http://localhost:8000`, igual que en local. Credenciales de ejemplo en `docker-compose.yml`
(`taekwondo`/`taekwondo` para la DB, `admin`/`admin` para el login de la API) — son solo para
desarrollo local, no usar en producción.

Para correr los tests contra esta Postgres en vez de SQLite (con los contenedores arriba). La suite
borra todas las tablas al empezar, así que usa su propia base `taekwondo_test`, nunca `taekwondo`
(la de desarrollo). Crearla una sola vez:

```bash
docker compose exec db createdb -U taekwondo taekwondo_test
```

```bash
DATABASE_URL="postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo_test" .venv/bin/pytest -q
```

**Modo caos** (`tests/chaos/`): un organizador desordenado que usa la API en cualquier orden, con
[Hypothesis](https://hypothesis.readthedocs.io/), y requests simultáneos repetidos. Revisa tras cada paso que no haya
`5xx` ni datos inconsistentes; si encuentra algo, imprime la secuencia mínima que lo reproduce. Necesita Postgres: en
SQLite se saltea (el CI lo corre en `pytest-postgres`), así que la suite diaria no lo nota.

```bash
# con DATABASE_URL a taekwondo_test, como arriba
.venv/bin/pytest -m chaos -q -s                               # perfil corto
HYPOTHESIS_PROFILE=caos .venv/bin/pytest -m chaos -q -s       # largo (~1 h); es el del cierre de una versión
```

El CI de cada PR usa el perfil `corto` (el de por defecto). **Fijar una falla como regresión:** `@example` no sirve en
una máquina de estados, así que la secuencia mínima que imprime Hypothesis se escribe como un test normal de la API en
el `tests/test_api_*.py` que corresponda (primero rojo, después el arreglo), como el de la fecha en otro año. Hypothesis
guarda además las fallas en `.hypothesis/` y las repite en tu máquina.

`docker compose down` para parar (el volumen `pgdata` persiste los datos entre reinicios).

## Despliegue (Neon + Render)

La base de datos vive en [Neon](https://neon.tech) y la app corre en
[Render](https://render.com) como Web Service con runtime **Docker** (usa el `Dockerfile` del
repo; las migraciones corren solas al arrancar). Variables de entorno en Render:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | connection string **directo** de Neon (host sin `-pooler`); se acepta con el prefijo `postgresql://` que entrega Neon, la app lo convierte a `postgresql+psycopg://` |
| `SECRET_KEY` | string largo y aleatorio |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | credenciales del administrador (login de la API) |
| `APP_ENV` | `production` — la app se niega a arrancar si `SECRET_KEY` o `ADMIN_PASSWORD` quedaron con el valor por defecto, o si `CORS_ORIGINS` contiene `*`. `staging` exige las mismas credenciales pero sí permite `CORS_ORIGINS=*` (para el servicio `dev`, que prueba contra frontends externos) |
| `FIREBASE_PROJECT_ID` | (opcional) id del proyecto de Firebase con el que se verifican los ID tokens de las cuentas (instructores, padres y atletas). Es solo el id, sin cuenta de servicio: la API baja las claves públicas de Google. Sin él, los tokens de Firebase dan `401` y el login del admin y del equipo sigue igual |
| `CORS_ORIGINS` | (opcional) orígenes de los frontends autorizados a llamar a la API desde el navegador, separados por comas; sin definir no se permite ninguno |
| `BREVO_API_KEY` | (opcional) clave de la API de [Brevo](https://www.brevo.com) para los correos de cierre de inscripciones (300 por día gratis). Sin ella los correos quedan retenidos en la bandeja que ve el admin (`GET /tournaments/{id}/outbox`) y se mandan después con `POST .../outbox/retry`. Con ella hace falta `MAIL_FROM`, o la app no arranca |
| `MAIL_FROM` | remitente de esos correos, un remitente verificado en Brevo (`correo@dominio` o `Nombre <correo@dominio>`) |
| `ORGANIZER_EMAIL` | (opcional) correo que recibe la copia de la lista de cada cuenta; sin definir no hay copia |

Render define `PORT` por su cuenta. Con `APP_ENV` `production` o `staging`, si `SECRET_KEY` mide menos de 32 bytes, la app se niega a
arrancar (nunca imprime el valor); generá una buena con
`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`. Plan gratis: el servicio se duerme tras ~15 min sin tráfico
y la primera visita siguiente tarda ~30-50 s.

## Versionado

Sigue [Semantic Versioning](https://semver.org/lang/es/). La versión vive en
[`app/version.py`](app/version.py), se muestra en `/health`
(sirve para saber qué versión corre en producción), y cada cambio se documenta en
[`CHANGELOG.md`](CHANGELOG.md). Mientras sea `0.y.z` la API puede cambiar entre versiones minor.

### Flujo de ramas

Todo el trabajo se hace en **`dev`**, con commits chicos (uno por sub-paso) y probando ahí.
Nada llega a producción hasta que se abre un pull request **`dev` → `main`**, lo que se hace
cuando se juntaron suficientes cambios para una versión. Render despliega desde `main`; el CI
(GitHub Actions) corre `pytest` en cada push a `main`/`dev` y en cada PR a `main`; en el PR
también `pytest-postgres`. Las migraciones de Alembic las valida el servicio `dev` de Render,
que las corre contra Neon en cada push a `dev`. En cada PR a `main`, Claude deja además una
revisión como comentarios (`claude-review.yml`, secreto `CLAUDE_CODE_OAUTH_TOKEN`); no bloquea
el merge.

### Para publicar una versión nueva

El procedimiento está en la skill `release` (`.claude/skills/release/SKILL.md`). Lo que importa saber: cada cambio
visible suma una línea en `[Unreleased]` de `CHANGELOG.md`; un último commit en `dev` sube `__version__` (un test
verifica que la última versión del `CHANGELOG.md` sea `__version__`); el pull request `dev` → `main` se mergea con
**merge commit** (sin squash ni rebase, para conservar los commits por sub-paso), queda bloqueado si falla `pytest` o
`pytest-postgres`, y Render despliega solo al llegar a `main`; después, verificar `/health`. El tag lo crea el usuario sobre
`main`, ya mergeado.

Para volver a una versión anterior: `git checkout v0.1.0` (o redeploy de ese commit desde
Render). Es seguro porque, dentro de `0.x`, las migraciones solo agregan (reglas y excepciones en
[`.claude/rules/migraciones.md`](.claude/rules/migraciones.md)).

## Tests

```bash
.venv/bin/pytest -q
```

## Autenticación de la API

Las lecturas de torneos, categorías, clubes, llaves y combates son **públicas**, salvo los torneos en
preparación (`draft`, 404) y la lista de inscritos antes del Pesaje (403), que sin token no se ven; con token se ve
todo. Todo lo que
escribe (`POST`, `PUT`, `PATCH` y `DELETE`) y las lecturas de **atletas e inscripciones** (llevan fecha de
nacimiento y peso, y hay menores) exigen un token. Se obtiene con el mismo usuario y clave del
admin (variables `ADMIN_USERNAME`/`ADMIN_PASSWORD`, ver [`.env.example`](.env.example); por
defecto `admin`/`admin`) y dura 8 horas, sin renovación automática. `SECRET_KEY` firma los tokens:

```bash
curl -X POST http://localhost:8000/api/v1/auth/login -d "username=admin&password=admin"
```

Responde `{"access_token": "...", "token_type": "bearer", "expires_in": 28800}`. Después se
manda en cada petición protegida como `Authorization: Bearer <access_token>`. Sin token en un
endpoint protegido, o con uno inválido o vencido en cualquiera, la API responde `401`. En Swagger (`/docs`) el botón **Authorize**
hace el login por vos. Si el token se filtra, el "botón de pánico" es cambiar `SECRET_KEY`:
invalida todos los tokens.

## Documentación de la API

La referencia está en `/docs` (Swagger, para probar), `/redoc` (más cómoda para leer) y
`/openapi.json` (el contrato, para generar clientes o importar en Postman), todo en español. Para
quien la consume desde otro proyecto hay una guía corta en [`docs/API.md`](docs/API.md): cómo leer una
llave y un flujo completo de ejemplo con `curl`. Un frontend en otro dominio necesita que su origen
esté en `CORS_ORIGINS` (ver arriba).

## Probar la API manualmente

Con el servidor corriendo (`uvicorn app.main:app --reload`), hay dos formas de probar los
endpoints a mano, además de los tests automáticos:

- **Swagger** en `http://localhost:8000/docs` (con **Authorize** para loguearte).
- **Postman o Insomnia:** importá `http://localhost:8000/openapi.json` y obtenés una colección
  completa con todos los endpoints.

## Estado del proyecto

- [x] Fase 0 — Esqueleto (git, estructura, docs)
- [x] Fase 1 — Modelo de datos + migraciones
- [x] Fase 2 — CRUD base vía API
- [x] Fase 3 — Generación de llaves
- [x] Fase 4 — Carga de resultados y propagación de ganador
- [x] Fase 7 — Docker + docker-compose (Postgres local)
- [x] Fase 8 — Despliegue (Neon + Render) — en producción: https://taekwondo-tournament-manager.onrender.com
- [ ] Fase 9 — Mejoras post-deploy (backlog abierto en [`docs/BACKLOG.md`](docs/BACKLOG.md))

Qué trajo cada versión está en [`CHANGELOG.md`](CHANGELOG.md).
