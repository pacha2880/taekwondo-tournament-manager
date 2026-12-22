# Torneos de taekwondo

API para organizar un torneo de taekwondo de punta a punta: inscripción, pesaje, llaves, cola de cada área, combates,
poomsae, medallas, ranking y correos. Solo JSON: la pantalla es un frontend aparte.

FastAPI · SQLAlchemy 2 · Pydantic 2 · Alembic · Postgres en producción, SQLite en local · Python 3.10

| Quiero | Está en |
|---|---|
| Usar la API | [`/docs`](https://taekwondo-tournament-manager.onrender.com/docs) y [`docs/API.md`](docs/API.md) |
| Cambiar el código | [`CLAUDE.md`](CLAUDE.md): las reglas, para personas y agentes |
| Saber por qué algo es así | [`docs/DECISIONS.md`](docs/DECISIONS.md) |
| Saber qué falta | [`docs/BACKLOG.md`](docs/BACKLOG.md) |
| Saber qué cambió | [`CHANGELOG.md`](CHANGELOG.md) |

## Correr

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --env-file .env
```

Queda en `http://localhost:8000/docs`, con SQLite (`dev.db`) y el usuario `admin` / `admin`. Con Postgres:
`docker compose up --build`. Cada variable de entorno está explicada en [`.env.example`](.env.example).

Datos de prueba: `.venv/bin/python scripts/seed_demo_api.py local` los carga y `scripts/reset_data.py local --seed` borra
**todo** antes. Con `dev` o `prod` en lugar de `local` actúan sobre esos servidores.

## Probar

```bash
.venv/bin/pytest -q                                    # todo, con SQLite: antes de cada commit
SIM_SEEDS=200 .venv/bin/pytest -q tests/simulation     # más torneos simulados
SIM_SEED=123 .venv/bin/pytest -q tests/simulation      # repite uno
```

Las carreras entre requests y el organizador caótico necesitan Postgres; el CI los corre en cada PR. En local, con
`docker compose up -d db`:

```bash
docker compose exec db createdb -U taekwondo taekwondo_test    # una sola vez
export DATABASE_URL=postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo_test
.venv/bin/pytest -q
HYPOTHESIS_PROFILE=caos .venv/bin/pytest -q -m chaos           # una hora; para cerrar una versión
```

La suite borra todas las tablas, así que se niega a correr en una base cuyo nombre no termine en `_test`.

## Desplegar

| Rama | Servicio | Base |
|---|---|---|
| `main` | [producción](https://taekwondo-tournament-manager.onrender.com/health) | Neon |
| `dev` | [dev](https://taekwondo-tournament-manager-dev.onrender.com/health), que también usa el frontend | rama `dev` de Neon |

Render construye el `Dockerfile` con cada push a su rama y las migraciones corren al arrancar. El trabajo entra a `dev` por
PR con el CI en verde; un PR de `dev` a `main` es una versión nueva (skill `release`).

**Volver atrás:** redeploy del tag anterior desde Render. Antes, si la base ya tiene estas migraciones:

| Volver a | Correr | Se pierde |
|---|---|---|
| 0.10.x | `alembic downgrade d8e3a5f1c724` | Categorías de poomsae, con inscripciones y puntajes |
| 0.9.x | `alembic downgrade c3e8a1d47f92` | Además, las llaves de exhibición |
| 0.8.1 o menos | No se puede | |
