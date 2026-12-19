# Decisiones de arquitectura (ADR liviano)

Registro corto de decisiones no obvias, con el porqué, para no tener que re-derivar el
razonamiento más adelante.

Cada entrada cuenta lo que se decidió en su fecha y no se reescribe: si algo cambia, se agrega una entrada y se
actualiza el estado acá.

## Índice

| Fecha | Decisión | Estado |
|---|---|---|
| 2026-09-11 | [Render + Neon en vez de Railway/Fly.io/Render-Postgres](#2026-09-11--render--neon-en-vez-de-railwayflyiorender-postgres) | Vigente |
| 2026-09-11 | [Integración con LLM fuera de alcance](#2026-09-11--integración-con-llm-fuera-de-alcance) | Vigente |
| 2026-09-11 | [`discipline` se mantiene aunque hoy solo tenga un valor](#2026-09-11--discipline-se-mantiene-aunque-hoy-solo-tenga-un-valor) | Vigente |
| 2026-09-11 | [Sin tabla oficial de pesos hardcodeada](#2026-09-11--sin-tabla-oficial-de-pesos-hardcodeada) | Reemplazada en parte por 2026-11-16: los pesos salen de la estructura del torneo |
| 2026-09-11 | [`Club` como entidad propia, obligatoria en `Athlete`](#2026-09-11--club-como-entidad-propia-obligatoria-en-athlete) | Vigente |
| 2026-09-12 | [Desarrollo dentro de WSL desde el día 0](#2026-09-12--desarrollo-dentro-de-wsl-desde-el-día-0) | Vigente |
| 2026-09-29 | [Revertir "MatchRead solo ids": agregar nombres de atletas a la API](#2026-09-29--revertir-matchread-solo-ids-agregar-nombres-de-atletas-a-la-api) | Vigente; hoy lo hace `fill_athlete_details` (antes `resolve_athlete_names`, que ahora solo resuelve los nombres) |
| 2026-10-01 | [Fase 7: `psycopg` (v3) en vez de `psycopg2`, migraciones en el entrypoint](#2026-10-01--fase-7-psycopg-v3-en-vez-de-psycopg2-migraciones-en-el-entrypoint) | Vigente |
| 2026-10-03 | [Fase 8: preparar la app para Render + Neon](#2026-10-03--fase-8-preparar-la-app-para-render--neon) | Vigente; `APP_ENV` se amplía en 2026-10-17 y `SECRET_KEY` en 2026-10-25 |
| 2026-10-04 | [Versionado semántico, empezando en 0.1.0](#2026-10-04--versionado-semántico-empezando-en-010) | Vigente, salvo el orden del backlog y «subir el minor en cada release» (hoy, la skill `release`) |
| 2026-10-15 | [API protegida con login y JWT (0.2.0)](#2026-10-15--api-protegida-con-login-y-jwt-020) | Vigente, salvo el largo de `SECRET_KEY` (2026-10-25) y «qué es público»: reemplazado en parte por 2026-11-02 (0.6.0) y 2026-11-26 (0.9.0) |
| 2026-10-15 | [Se quitan los `.http`; la app avisa si `SECRET_KEY` es corta](#2026-10-15--se-quitan-los-http-la-app-avisa-si-secret_key-es-corta) | Vigente, salvo el aviso de `SECRET_KEY` (2026-10-25) |
| 2026-10-16 | [API para frontends externos: CORS y documentación (0.3.0)](#2026-10-16--api-para-frontends-externos-cors-y-documentación-030) | Vigente, salvo la lista de métodos de CORS (hoy, `app/cors.py`) |
| 2026-10-17 | [`APP_ENV=staging`, para que el servicio `dev` pueda aceptar `CORS_ORIGINS=*`](#2026-10-17--app_envstaging-para-que-el-servicio-dev-pueda-aceptar-cors_origins) | Vigente |
| 2026-10-23 | [CI del atleta (0.4.0)](#2026-10-23--ci-del-atleta-040) | Vigente |
| 2026-10-24 | [Editar atletas y clubes (0.4.0)](#2026-10-24--editar-atletas-y-clubes-040) | Reemplazada en parte por 2026-11-23: también cuentan edad y grado; `null` también borra `height_cm` |
| 2026-10-25 | [Búsqueda de atletas (0.4.0)](#2026-10-25--búsqueda-de-atletas-040) | Vigente |
| 2026-10-25 | [`SECRET_KEY` corta: de aviso a error](#2026-10-25--secret_key-corta-de-aviso-a-error) | Vigente |
| 2026-10-26 | [El servidor numera los rounds (0.5.0)](#2026-10-26--el-servidor-numera-los-rounds-050) | Numeración reemplazada en la 0.6.0: el cliente envía `round_number`, que tiene que ser el siguiente. Sigue vigente no corregir rounds |
| 2026-10-27 | [Ciclo de vida del torneo, parte 1: el estado manda (0.6.0)](#2026-10-27--ciclo-de-vida-del-torneo-parte-1-el-estado-manda-060) | Vigente, salvo `create_category`, que ya no existe (0.8.0). «Inscripciones solo en `draft`» y «`start` solo desde `draft`»: reemplazadas en parte por 2026-11-26 (se inscribe en `registration_open` y `start` sale del Pesaje) |
| 2026-10-29 | [Ciclo de vida del torneo, parte 2: llaves y resultados solo en curso (0.6.0)](#2026-10-29--ciclo-de-vida-del-torneo-parte-2-llaves-y-resultados-solo-en-curso-060) | Reemplazada en parte por 2026-11-26: `start` sortea todas las llaves y `create_bracket` (`POST .../bracket`) ya no existe (0.9.0); sigue vigente que los resultados solo se cargan en curso |
| 2026-11-02 | [Lista pública de inscritos en la API (0.6.0)](#2026-11-02--lista-pública-de-inscritos-en-la-api-060) | Vigente; desde 2026-11-26 suma `weigh_in_status` (nunca los kilos) |
| 2026-11-10 | [Listados de categorías e inscripciones siempre filtrados](#2026-11-10--listados-de-categorías-e-inscripciones-siempre-filtrados) | Revertida por 2026-11-12 |
| 2026-11-12 | [Filtros de los listados otra vez opcionales](#2026-11-12--filtros-de-los-listados-otra-vez-opcionales) | Vigente |
| 2026-11-13 | [Grado fijo del atleta y cómo se retira `belt_rank` (0.7.0)](#2026-11-13--grado-fijo-del-atleta-y-cómo-se-retira-belt_rank-070) | Reemplazada en parte por 2026-11-26: la columna `belt_rank` ya se borró |
| 2026-11-14 | [Solo API: se eliminaron las vistas HTML](#2026-11-14--solo-api-se-eliminaron-las-vistas-html) | Vigente |
| 2026-11-16 | [Estructura de categorías del torneo (0.8.0)](#2026-11-16--estructura-de-categorías-del-torneo-080) | Reemplazada en parte por 2026-11-25 y 2026-11-26: `belt_group` ya no está; ya no hay categorías históricas |
| 2026-11-22 | [Pesos con un decimal como máximo](#2026-11-22--pesos-con-un-decimal-como-máximo) | Vigente |
| 2026-11-23 | [`category_mismatch` revisa edad y grado](#2026-11-23--category_mismatch-revisa-edad-y-grado) | Reemplazada en parte por 2026-11-26: ya no hay categorías históricas ni atletas sin grado |
| 2026-11-25 | [Las categorías se distinguen por su grupo; `belt_group` sale de la API (0.8.1)](#2026-11-25--las-categorías-se-distinguen-por-su-grupo-belt_group-sale-de-la-api-081) | Reemplazada en parte por 2026-11-26: la columna `belt_group` ya se borró y no hay categorías históricas |
| 2026-11-26 | [Bases vaciadas y fuera el soporte de datos viejos](#2026-11-26--bases-vaciadas-y-fuera-el-soporte-de-datos-viejos) | Vigente |
| 2026-11-26 | [Ciclo del torneo de la 0.9.0: un solo camino, fecha límite y peso oficial en la inscripción](#2026-11-26--ciclo-del-torneo-de-la-090-un-solo-camino-fecha-límite-y-peso-oficial-en-la-inscripción) | Vigente |
| 2026-11-29 | [Podio, ranking, exhibición y retiro de la 0.10.0](#2026-11-29--podio-ranking-exhibición-y-retiro-de-la-0100) | Reemplazada en parte por 2026-11-30 (medallas y sin pelea) |
| 2026-11-30 | [Medallas con retiros y descalificados (0.10.0)](#2026-11-30--medallas-con-retiros-y-descalificados-0100) | Vigente |
| 2026-12-01 | [Orden del backlog: el día del evento antes que las cuentas](#2026-12-01--orden-del-backlog-el-día-del-evento-antes-que-las-cuentas) | Vigente |
| 2026-12-03 | [Respuestas de Abel a los documentos del día del evento, roles, cuentas y poomsae](#2026-12-03--respuestas-de-abel-a-los-documentos-del-día-del-evento-roles-cuentas-y-poomsae) | Vigente |
| 2026-12-04 | [Fábrica: PRs a `dev`, esqueleto en serie y carriles en paralelo](#2026-12-04--fábrica-prs-a-dev-esqueleto-en-serie-y-carriles-en-paralelo) | Vigente |
| 2026-12-04 | [Simulador: el sorteo se fija desde el test](#2026-12-04--simulador-el-sorteo-se-fija-desde-el-test) | Vigente |
| 2026-12-04 | [Modo caos con Hypothesis; bloqueo de filas contra requests repetidos](#2026-12-04--modo-caos-con-hypothesis-bloqueo-de-filas-contra-requests-repetidos) | Vigente |
| 2026-12-04 | [Cola de áreas: detalles de la 0.11.0](#2026-12-04--cola-de-áreas-detalles-de-la-0110) | Vigente |
| 2026-12-04 | [Reglas de la 0.12.0: roles, correcciones, abandono y premiación](#2026-12-04--reglas-de-la-0120-roles-correcciones-abandono-y-premiación) | Vigente |
| 2026-12-09 | [Premiación: lugar provisional, entrega que no se revierte y desmarcar](#2026-12-09--premiación-lugar-provisional-entrega-que-no-se-revierte-y-desmarcar) | Vigente |
| 2026-12-09 | [Correcciones y abandono: detalles técnicos de la 0.12.0](#2026-12-09--correcciones-y-abandono-detalles-técnicos-de-la-0120) | Vigente |
| 2026-12-07 | [SSE de la pantalla en vivo que escala (0.11.0)](#2026-12-07--sse-de-la-pantalla-en-vivo-que-escala-0110) | Vigente |
| 2026-12-09 | [Reglas de la 0.13.0: cuentas, inscripción pública y correos de cierre](#2026-12-09--reglas-de-la-0130-cuentas-inscripción-pública-y-correos-de-cierre) | Vigente |
| 2026-12-09 | [Esqueleto de la 0.13.0: tokens de Firebase con PyJWT, rutas de la cuenta y bandeja de correos](#2026-12-09--esqueleto-de-la-0130-tokens-de-firebase-con-pyjwt-rutas-de-la-cuenta-y-bandeja-de-correos) | Vigente |
| 2026-12-10 | [Correos de cierre: vigilante, envío y límite diario](#2026-12-10--correos-de-cierre-vigilante-envío-y-límite-diario) | Vigente |
| 2026-12-10 | [Cuentas de la 0.13.0: claves de Google en caché, cuenta tras verificar el correo y una sola regla de inscribir](#2026-12-10--cuentas-de-la-0130-claves-de-google-en-caché-cuenta-tras-verificar-el-correo-y-una-sola-regla-de-inscribir) | Vigente |
| 2026-12-10 | [Editar un atleta confirmado mueve su inscripción en vez de retirarla](#2026-12-10--editar-un-atleta-confirmado-mueve-su-inscripción-en-vez-de-retirarla) | Vigente |
| 2026-12-10 | [Esqueleto de la 0.14.0: puntaje de poomsae, mínimos en el grupo de grado y una inscripción por modalidad](#2026-12-10--esqueleto-de-la-0140-puntaje-de-poomsae-mínimos-en-el-grupo-de-grado-y-una-inscripción-por-modalidad) | Vigente |
| 2026-12-10 | [Reglas de la 0.14.0: poomsae](#2026-12-10--reglas-de-la-0140-poomsae) | Vigente |
| 2026-12-16 | [Medallas, ranking y premiación de poomsae](#2026-12-16--medallas-ranking-y-premiación-de-poomsae) | Vigente |
| 2026-12-16 | [Ausente en poomsae y decisiones de la revisión](#2026-12-16--ausente-en-poomsae-y-decisiones-de-la-revisión) | Vigente |
| 2026-12-16 | [Código sin comentarios ni docstrings](#2026-12-16--código-sin-comentarios-ni-docstrings) | Vigente |
| 2026-12-18 | [Los 422 de formato dicen en español qué está mal](#2026-12-18--los-422-de-formato-dicen-en-español-qué-está-mal) | Vigente |
| 2026-12-18 | [Ruta inexistente y método no aceptado, en español](#2026-12-18--ruta-inexistente-y-método-no-aceptado-en-español) | Vigente |
| 2026-12-18 | [Reenviar el mismo puntaje de poomsae es un 200](#2026-12-18--reenviar-el-mismo-puntaje-de-poomsae-es-un-200) | Vigente |
| 2026-12-18 | [Quitar la marca de ausente dos veces es un 204](#2026-12-18--quitar-la-marca-de-ausente-dos-veces-es-un-204) | Vigente |

## 2026-09-11 — Render + Neon en vez de Railway/Fly.io/Render-Postgres

Investigado en 2026: Railway ya no tiene tier gratis real (solo $5 de crédito único),
Fly.io ya no da tier gratis a cuentas nuevas (solo trial de 2h) y pide tarjeta. Render sigue
con tier gratis real (750h/mes, sin tarjeta) pero su Postgres gratis expira a los 90 días.
Neon tiene Postgres gratis sin fecha de expiración. Combo elegido: Render (web service) +
Neon (Postgres), ambos gratis indefinidamente, para un proyecto portafolio que debe seguir
vivo en el tiempo.

## 2026-09-11 — Integración con LLM fuera de alcance

El job posting menciona LLM APIs/LangChain/Bedrock como *nice-to-have*, no como requisito.
No hay una necesidad real del dominio (torneos de taekwondo) que un LLM resuelva mejor que
lógica normal. Se descarta del plan inicial; se reconsidera solo si sobra tiempo al final,
como feature aislada y justificada (no forzada).

## 2026-09-11 — `discipline` se mantiene aunque hoy solo tenga un valor

`Category.discipline` (hoy solo `SPARRING`) se mantiene desde el modelo inicial en vez de
agregarse después. Agregar una columna nueva a una tabla que ya tiene datos en producción es
una migración con más riesgo que agregar una columna vacía a un modelo nuevo. Es una decisión
barata de tomar ahora y cara de tomar después.

## 2026-09-11 — Sin tabla oficial de pesos hardcodeada

Las tablas de peso por categoría (cinturón/edad/género) varían por federación y país, y
cambian con el tiempo. En vez de modelarlas como datos fijos del sistema, `Category` tiene un
`weight_label` de texto libre que el admin define al crear cada categoría del torneo. Esto
evita mantener datos regulatorios que no son el problema que este proyecto busca resolver.

## 2026-09-11 — `Club` como entidad propia, obligatoria en `Athlete`

Un atleta pertenece siempre a un club (no es opcional, no cambia por torneo). Se modela como
`Club(id, name)` + `Athlete.club_id` (FK obligatoria) en vez de un campo de texto libre en
`Athlete`, para no duplicar nombres de club con variaciones de escritura.

## 2026-09-12 — Desarrollo dentro de WSL desde el día 0

El usuario tiene Windows como host pero el despliegue es Linux (Render) y ya tenía WSL con
Ubuntu-22.04 instalado. En vez de dividir el desarrollo entre venv nativo de Windows y Docker
en WSL, todo el proyecto (venv, git, Docker cuando llegue la fase 7) vive dentro de WSL, en el
filesystem nativo de la distro (no en `/mnt/c/...`, que es notablemente más lento y da
problemas con file-watchers). Esto evita divergencias entre "funciona en mi máquina" (Windows)
y "falla en el contenedor" (Linux). Se verificó Python 3.10.12 disponible (no 3.12; ninguna
feature del plan lo requiere) y que Docker todavía no tiene la integración WSL activada en
esta máquina — pendiente antes de la fase 7, no bloqueante ahora.

## 2026-09-29 — Revertir "MatchRead solo ids": agregar nombres de atletas a la API

En la Fase 5 se decidió que `MatchRead` expusiera solo ids de atletas (no nombres), para no
acoplar el contrato JSON a una necesidad de presentación. En la práctica, los tres
consumidores necesitan los nombres siempre — nadie quiere ids solos. Mantener la API "pura" estaba
protegiendo un caso de uso hipotético (un consumidor futuro que sí quisiera solo ids) a costa
de un problema real y actual: la misma lógica de resolución de nombres (batch query para
evitar N+1) estaba duplicada.

Se agregó `athlete_red_name`/`athlete_blue_name`/`winner_name` a `MatchRead`
(`app/schemas.py`), y se centralizó la resolución en `resolve_athlete_names(db, matches)`
(`app/services/brackets.py`) — la única función que hace esa consulta batch. La reusan
`app/api/brackets.py` y `app/api/matches.py`; ninguno vuelve a escribirla por su cuenta.

Detalle de implementación: como `Match` (el modelo ORM) no tiene atributos `*_name`, no se
puede confiar en la conversión automática `from_attributes=True` para esos tres campos.
`app/api/brackets.py`/`app/api/matches.py` construyen `MatchRead`/`BracketRead` con
`model_validate` y después les asignan los nombres resueltos por atributo (los modelos de
Pydantic v2 son mutables salvo que se marquen `frozen=True`) — no hace falta reconstruir el
objeto con `model_copy`.

## 2026-10-01 — Fase 7: `psycopg` (v3) en vez de `psycopg2`, migraciones en el entrypoint

Driver de Postgres elegido: `psycopg[binary]` (psycopg 3), no `psycopg2-binary`. Psycopg 3 es
el sucesor activamente mantenido, con soporte oficial de SQLAlchemy 2.0 vía el dialecto
`postgresql+psycopg://`, y no hay ninguna razón para arrancar un proyecto nuevo en 2026 sobre
la versión vieja.

Las migraciones de Alembic corren automático al arrancar el contenedor (`docker-entrypoint.sh`
hace `alembic upgrade head` antes de `exec "$@"`), no como un paso manual separado. Para una
sola instancia (que es lo que hay acá, y lo que habrá en Render en la fase 8) esto es seguro y
más simple que coordinar un paso de migración aparte — si en algún momento hubiera múltiples
instancias arrancando en paralelo, correr la migración en el entrypoint de cada una dejaría de
ser seguro (dos procesos compitiendo por aplicar la misma migración) y habría que moverla a un
paso de release separado.

**Corrección post-commit (2026-10-02)**: la primera vez que se afirmó haber corrido la suite
contra Postgres, esa verificación era falsa — `tests/conftest.py` tenía `"sqlite:///:memory:"`
hardcodeado en la fixture `client`, así que `DATABASE_URL=postgresql+psycopg://... pytest` no
tenía ningún efecto; los tests seguían corriendo contra SQLite sin importar la variable de
entorno. Se detectó al reproducir la verificación de punta a punta antes de un commit. Fix: la
fixture ahora lee `DATABASE_URL` (default `sqlite:///:memory:` si no está seteada) y arma el
engine según corresponda — `StaticPool`/`check_same_thread` solo para SQLite, que son
irrelevantes (y `check_same_thread` ni siquiera válido) para Postgres. Como Postgres es un
servidor persistente y no una base nueva por test como `:memory:`, hace falta
`Base.metadata.drop_all(bind=engine)` antes de `create_all` en cada test para mantener el
mismo aislamiento entre tests que ya daba SQLite gratis.

Con el fix, se confirmó la paridad SQLite/Postgres que esta fase existía para probar: se
corrió toda la suite de pytest apuntando al Postgres real de Docker (no solo a SQLite en
memoria) y los 92 tests pasaron igual, incluyendo las columnas `Enum` (que SQLAlchemy mapea a
un tipo `ENUM` nativo con validación en Postgres, y a un simple `VARCHAR` sin validar en
SQLite) — 24.6s contra Postgres vs. 4.1s contra SQLite, tiempos consistentes con que esta vez
sí viajó por red de verdad.

Nota de entorno (no de diseño): instalar Docker en esta WSL rompió la resolución DNS de la
distro (dejó `generateResolvConf = false` en `/etc/wsl.conf` sin nada que generara
`/etc/resolv.conf`). Se arregló escribiendo un `nameserver` fijo a mano — ver la sección
Entorno de `CLAUDE.md` si vuelve a pasar.

## 2026-10-03 — Fase 8: preparar la app para Render + Neon

**Render con runtime Docker**, no Python nativo: es la misma imagen que ya se probó contra
Postgres en la fase 7, así que lo que corre en producción es lo que se verificó.

**Postgres de Neon, no el de Render**: el Postgres gratis de Render expira a los 90 días; el de
Neon no vence. Región: Ohio (`us-east-2`) en ambos para que las consultas no crucen el país.

**Normalizar el prefijo de `DATABASE_URL`** (`normalize_database_url` en `app/database.py`):
Neon entrega `postgresql://...` y SQLAlchemy, sin driver explícito, usa `psycopg2` (no
instalado; el proyecto usa psycopg 3, que se pide con `postgresql+psycopg://`). Se normaliza en
código para poder pegar el string de Neon sin editarlo — editarlo a mano funcionaba igual, pero
es un olvido fácil que tira la app al arrancar.

**Bloqueo de credenciales por defecto en producción** (`app/config.py`): sin `SECRET_KEY` o
`ADMIN_PASSWORD` configurados, el código cae a `dev-secret-key`/`admin`, y en Render eso
dejaría un panel admin abierto en internet sin ningún aviso. No se puede detectar "estoy en
producción" mirando `DATABASE_URL` (`docker compose` local también usa Postgres con
credenciales de desarrollo), así que se usa una variable explícita, `APP_ENV=production`, que
solo se define en Render. Es un nombre propio del proyecto, no algo que FastAPI lea. Sin
`APP_ENV` no se revisa nada — por eso es parte de la lista de variables obligatorias de
Render. `ADMIN_USERNAME` no se valida: que sea `admin` no es el riesgo, la contraseña sí.

**`$PORT` en el `CMD` del `Dockerfile`**: Render asigna el puerto por la variable `PORT`;
`${PORT:-8000}` mantiene 8000 para local y `docker compose`. Se usa `exec` para que uvicorn
reciba directamente las señales de apagado.

**Connection string directo de Neon, no el pooled** (host sin `-pooler`): el endpoint con
pooling pasa por pgbouncer, que puede dar problemas con las migraciones de Alembic y con los
prepared statements de psycopg 3; el pooling solo aporta cuando hay muchísimas conexiones
simultáneas, y esta app tendrá muy pocas.

## 2026-10-04 — Versionado semántico, empezando en 0.1.0

La app ya está en producción y el backlog trae cambios de comportamiento, así que se adopta
[SemVer](https://semver.org/lang/es/) para poder volver a versiones anteriores y documentar
qué trae cada una.

**Empezar en `0.1.0`, no en `0.0.0` ni en `1.0.0`.** `0.0.0` significaría "nada publicado" y ya
hay producción. `1.0.0` declara una API pública estable, y todavía no lo es: el backlog incluye
reglas que cambian el comportamiento de `/api/v1/...` (ej. rechazar cargar resultados en un
torneo en borrador). SemVer permite eso dentro de `0.y.z`, y su FAQ recomienda arrancar en
`0.1.0` y subir el minor en cada release. `1.0.0` queda para cuando la API se declare estable.

**Una sola fuente de verdad: `app/version.py`.** No se usa `git describe` porque
`.dockerignore` excluye `.git` y la imagen que construye Render no tiene historial. La versión
se muestra en `/health`, que permite saber qué versión corre en producción sin abrir el navegador. Exponerla es
inofensivo en esta app y útil para verificar un deploy.

**Migraciones solo aditivas dentro de `0.x`** (columnas nuevas opcionales; nunca borrar ni
renombrar). Es lo que hace seguro volver a un tag anterior: el código viejo sigue funcionando
sobre una base ya migrada. Un cambio destructivo se haría en dos versiones (agregar lo nuevo
y migrar el código, y recién en una versión posterior borrar lo viejo).

**`CHANGELOG.md`** en formato Keep a Changelog, y un test que falla si su última versión
publicada no coincide con `app/version.py`, para que no se desincronicen.

**Orden del backlog (tres pasadas de análisis):** 0.2.0 admin más seguro, 0.3.0 datos de
atletas, 0.4.0 ciclo de vida del torneo, 0.5.0 campeones, 0.6.0 en vivo. La 0.3.0 va antes
que el ciclo de vida a propósito: tiene la única migración de esquema y es simple, así que
ensaya el camino commit → push → deploy → migración → rollback antes de los cambios de
comportamiento. Detalle en `docs/BACKLOG.md`.

## 2026-10-15 — API protegida con login y JWT (0.2.0)

**El problema.** Ningún endpoint de `/api/v1` exigía autenticación, así que cualquiera que abriera `/docs` podía crear y modificar
datos en producción. Se hizo visible al aparecer un consumidor externo (el frontend de un amigo,
en otra tecnología), pero el agujero existía desde antes.

**Token en la cabecera, no cookie.** Con un frontend en otro dominio, la cookie cruzada exige
`SameSite=None`, `credentials` en CORS, la bloquean cada vez más navegadores y abre la puerta a
CSRF. Un token que el frontend agrega a mano en `Authorization: Bearer` no sufre CSRF (una página
ajena no puede hacer que el navegador lo adjunte sola).

**JWT (HS256, PyJWT) y no un token propio de `itsdangerous`.** Para el servidor son equivalentes
(ambos *stateless*), pero JWT es el estándar: el frontend de otra tecnología puede leer el `exp`,
Swagger y las librerías lo entienden, y es lo que se espera en el mercado. El costo es una
dependencia pequeña. Al verificar se fija `algorithms=["HS256"]` (evita el error clásico de
aceptar `alg: none`; hay un test) y se exigen `exp` y `sub`.

**Login con formulario OAuth2** (`POST /api/v1/auth/login`): es la forma estándar y hace que
Swagger muestre el botón **Authorize**. Mismo usuario y clave del admin; la comparación es de
tiempo constante y vive en `app/auth.py`. `SECRET_KEY` y las
credenciales se leen desde `app/config.py` en vez de tres lugares distintos.

**8 horas, sin renovación automática.** El token no se puede revocar antes de vencer (nadie lo
guarda). Ocho horas cubren una jornada de torneo; un refresh token agregaría almacenamiento,
rotación y revocación que no se justifican hoy. El "botón de pánico" es cambiar `SECRET_KEY`
(invalida todos los tokens).

**Qué es público y qué no.** Públicos: torneos, categorías, clubes, llaves y combates (solo
nombres). Con token: todo `POST`/`PATCH`, y `GET` de atletas e inscripciones, porque devuelven fecha
de nacimiento y peso y hay menores. Si el frontend externo necesita mostrar "quiénes están
inscritos" antes de que exista la llave, se agregará un endpoint público que devuelva solo nombre
y club.

**Cómo se aplica.** La constante `ADMIN_ONLY = [Depends(require_api_admin)]` se pasa como
`dependencies=ADMIN_ONLY` en cada endpoint protegido.

**Test de inventario sobre el esquema OpenAPI, no sobre `app.routes`.** La primera versión del
test recorría `app.routes` buscando `APIRoute`; en FastAPI 0.141 los routers incluidos quedan como
objetos `_IncludedRouter` anidados, así que el recorrido no veía ninguna ruta y el test **pasaba en
vacío** sin verificar nada. Se detectó al ver que el conjunto de rutas sin proteger salía vacío. El
test ahora lee `app.openapi()["paths"]` (donde cada operación protegida declara su `security`, que
es además lo que ve quien consuma `/docs`), afirma que ve `POST /api/v1/clubs` para no poder pasar
vacío, y se comprobó con una prueba de mutación (quitar la protección de un endpoint hace fallar el
test). Un endpoint nuevo sin proteger y fuera de la lista `PUBLIC_ENDPOINTS` rompe el test.

**Margen de 30 s de reloj (`leeway`).** Los tests fallaban de forma intermitente (~1 de cada 50
corridas) con `401 Token inválido`. Con un registro temporal de la excepción se vio
`ImmatureSignatureError: The token is not yet valid (iat)`: el `iat` del token recién creado estaba
~2 s *adelante* de la hora de la verificación, es decir, el reloj de WSL2 retrocedió al
resincronizarse con Windows entre crear y verificar el token. Es la causa conocida de este síntoma,
y también ocurre en producción cuando dos instancias tienen relojes levemente distintos. La
solución estándar es tolerar un margen pequeño al verificar (`leeway`); aplica también al
vencimiento (un token vence hasta 30 s tarde, sin consecuencias prácticas). Hay un test del margen.

**Fixtures de test.** `client` manda un token válido por defecto (así los tests existentes no
cambian), `anon_client` comparte la misma base sin token, y un fixture automático fija un
`SECRET_KEY` de 32 bytes o más para no ensuciar la salida con `InsecureKeyLengthWarning` (PyJWT
avisa si la clave de HS256 es corta; la de producción la genera Render y es larga, pero **no se
valida su largo**: si `SECRET_KEY` fuera corta, PyJWT solo advertiría).

## 2026-10-15 — Se quitan los `.http`; la app avisa si `SECRET_KEY` es corta

**Se eliminó la carpeta `http/`** (archivos de REST Client). Con la API protegida, mantenerlos
exigía loguearse en cada archivo y agregar un archivo por cada endpoint nuevo, sin que nada los
verificara (y no se pudieron probar con la extensión real). Lo que cubrían ya lo hacen
`pytest` (comportamiento), Swagger con **Authorize** (exploración a mano) y la colección que se
importa desde `/openapi.json` en Postman o Insomnia. Siguen en el historial de git.

**Aviso de `SECRET_KEY` corta, no error.** PyJWT solo avisa cuando firma o verifica un token, y
una sola vez por proceso, así que es fácil no enterarse. La app ahora escribe una línea en los
logs al arrancar (solo con `APP_ENV=production`, para no molestar en desarrollo) si la clave mide
menos de 32 bytes, que es el mínimo que recomienda el RFC 7518 para HS256. Es un aviso y no un
error a propósito: si la clave real fuera corta, un error dejaría la app caída en producción en el
próximo deploy. Nunca imprime el valor. Se puede endurecer a error cuando se hayan verificado las
claves de dev y producción.

## 2026-10-16 — API para frontends externos: CORS y documentación (0.3.0)

**CORS con lista explícita y sin cookies.** Un frontend en otro dominio no puede leer las respuestas
si el servidor no lo autoriza (lo aplican los navegadores; `curl` y Postman lo ignoran, así que CORS
no protege la API: eso lo hace la autenticación). `CORS_ORIGINS` es una lista separada por comas; sin
definirla no se permite ningún origen, y con `APP_ENV=production` la app **se niega a arrancar si la
lista contiene `*`**. Como el token viaja en la cabecera `Authorization` y no hay cookies,
`allow_credentials=False`. Se permiten solo `GET`, `POST`, `PATCH` y `OPTIONS`, y las cabeceras `Authorization` y
`Content-Type`. El middleware de CORS se agrega al final para quedar como el más externo y responder
los *preflight* (`OPTIONS`) antes de que cualquier otra capa los toque; el preflight de un `POST`
protegido pasa sin token a propósito, porque el navegador nunca manda credenciales en un preflight.
Se separó en `app/cors.py` (`parse_origins` y `add_cors`) para poder probarlo sobre una app mínima sin
recargar `app.main`. Se quita la `/` final de cada origen al leerlo: un origen con barra final nunca
coincidiría con el que envía el navegador.

**Documentación en español, con los identificadores en inglés.** La consume gente ajena al proyecto, así
que las descripciones, los resúmenes y los nombres de los grupos van en español; rutas, campos y
valores de enums siguen en inglés (son el contrato). Los grupos (`tags`) quedaron fijados porque los
generadores de clientes los usan para nombrar clases: renombrarlos después rompería el código de quien
ya generó el suyo. Las descripciones viven en el código, junto a cada endpoint (`summary`,
`description`, `responses`) y en `Field(description=...)` de `app/schemas.py`, escritas una sola vez
en las clases `*Base` y heredadas por `Create`/`Read`; el texto general y los grupos están en
`app/api_docs.py`. Los enums se explican con su docstring, que Pydantic vuelca al esquema.

**`operationId` = nombre de la función** (`generate_unique_id_function=lambda route: route.name`):
pasa de `create_club_api_v1_clubs_post` a `create_club`. Los nombres de las funciones ya son únicos
entre routers y un test lo verifica. Es un cambio para quien hubiera generado un cliente, pero todavía
nadie lo había hecho.

**El 422 no se declara con el helper de errores.** FastAPI ya documenta el 422 de validación de formato;
los 422 de reglas de negocio (género y peso en inscripciones, empate en un round, rangos inválidos en una
categoría) se explican en la descripción del endpoint. `errors()` falla si se le pasa un 422 para evitar
pisar la respuesta estándar sin darse cuenta.

**Login simplificado.** `OAuth2PasswordRequestForm` agregaba al formulario `grant_type`, `scope`,
`client_id` y `client_secret`, que nunca se usaron y que además no se pueden documentar. Se reemplazó por
dos campos `Form` (`username`, `password`). El botón **Authorize** de Swagger sigue funcionando porque
depende del esquema de seguridad (`OAuth2PasswordBearer`) y no de este formulario; los campos extra que
manda Swagger se ignoran.

**Tests guardianes** (`tests/test_api_docs.py`), en la misma línea que el de autenticación: fallan si una
operación no tiene resumen propio (no el generado a partir del nombre de la función) ni descripción, si
no pertenece a exactamente un grupo declarado, si requiere token y no documenta el 401, si tiene un
parámetro de ruta y no documenta el 404, si algún campo o enum queda sin descripción, si hay `operationId`
repetidos o con restos de la ruta, o si aparecen rutas que no son de la API en el esquema. Se comprobó con pruebas de
mutación (quitar la descripción de un campo y de un endpoint hace fallar los tests).

## 2026-10-17 — `APP_ENV=staging`, para que el servicio `dev` pueda aceptar `CORS_ORIGINS=*`

**El problema.** `check_production_settings` solo validaba algo cuando `APP_ENV == "production"`
exactamente — cualquier otro valor (vacío, `development`, o lo que fuera) se salteaba **tanto** el
chequeo de credenciales por defecto **como** el de `CORS_ORIGINS=*`. El servicio `dev` de Render está
desplegado y es público (lo usa el frontend externo del amigo del usuario para probar con distintos
orígenes sin tener que actualizar una lista a mano), así que quedaba en la misma categoría que
`docker compose` local: si alguien se olvidaba de configurar `SECRET_KEY`/`ADMIN_PASSWORD` ahí, la app
arrancaba igual con los valores por defecto, expuestos en internet.

**La solución no es un tercer ambiente más laxo, es separar las dos condiciones.** Se agregó
`DEPLOYED_ENVIRONMENTS = {"production", "staging"}` en `app/config.py`: ambos exigen credenciales
propias (ahí `staging` es tan estricto como `production`), pero el rechazo de `CORS_ORIGINS=*` sigue
siendo exclusivo de `production` — es la única excepción real que necesitaba el servicio `dev`.
`warn_if_short_secret_key` también pasa a mirar `DEPLOYED_ENVIRONMENTS` en vez de solo `production`,
por la misma razón: un `staging` público con una clave corta es tan riesgoso como uno en producción.

## 2026-10-23 — CI del atleta (0.4.0)

**Opcional y único cuando existe.** Se había planteado obligatorio, pero el cliente confirmó que hay niños
pequeños sin CI, así que el campo es opcional en la base, en la API y en el admin. Una columna `NULL`able con
índice único admite varios `NULL` en SQLite y en Postgres, de modo que hay un solo criterio en todas las
capas y la migración solo agrega. Los atletas ya cargados quedan sin CI (no se inventan valores de relleno,
que además podrían chocar con un CI real). Omitir el campo, enviar `null` o enviar texto
vacío o en blanco (`""`) significan lo mismo, "sin CI", en la API y en el admin: lo resuelve el validador de
`app/schemas.py`, un solo lugar. Las respuestas siempre devuelven `null`.

**Formato: `[0-9]{5,9}(?:-[0-9A-Z]{2})?`.** Se pidió esta expresión y se revisó si alcanza. Cubre el CI
boliviano (número de 5 a 9 dígitos) y el complemento que se agrega para distinguir a dos personas con el mismo
número. Dos ajustes: (1) `[0-9]` en lugar de `\d`, porque en Python `\d` acepta dígitos de otros alfabetos
(por ejemplo árabe-índicos); (2) antes de validar se recortan espacios y se pasa a mayúsculas, así
`1234567-1a` no se rechaza ni se duplica. La unicidad es sobre el texto completo, porque el mismo número con
otro complemento es otra persona. **Limitación aceptada:** no admite CI de extranjeros con otros formatos ni
pasaportes. Si aparece el caso, se relaja la regla en `CI_REGEX` (`app/schemas.py`), que es el único lugar
donde está definida; el `pattern` se publica en el esquema OpenAPI para que el frontend externo valide igual.

**Mensaje en español sin `Field(pattern=...)`.** Con `pattern`, Pydantic responde en inglés ("String should
match pattern"); un validador (`AfterValidator`) con `ValueError` da el mensaje en español que ve el admin. El `pattern`
se publica aparte con `json_schema_extra`, a partir de la misma constante.

## 2026-10-24 — Editar atletas y clubes (0.4.0)

**`PATCH` con campos opcionales, igual que el de torneos.** Lo que no se envía no cambia y un `null` se ignora,
con una excepción: `ci`, donde `null` o `""` significa "borrar el CI" (se distingue de "no enviado" con
`exclude_unset`). El club del atleta se puede cambiar: corrige un error de carga o un traspaso, y las llaves
solo guardan nombres. La normalización del CI quedó en un tipo anotado (`NormalizedCi`) que comparten el alta y
la edición.

**Qué pasa al cambiar género o peso de un atleta inscrito** (la inscripción valida género y peso contra la
categoría; la edad no se valida, así que la fecha de nacimiento se edita siempre). La regla sale de la idea de
que cada inscripción pertenece a un torneo con un estado:

- **En curso:** se rechaza (`409`) si el nuevo valor ya no encaja en la categoría: no hay retiro posible
  porque la llave ya está sorteada, y sacarlo cambiaría las reglas del juego a mitad. Si sigue encajando se
  permite, igual que en borrador: no cambia la categoría ni la llave, y bloquearlo impediría corregir un
  error de tipeo o actualizar el peso para un torneo siguiente hasta que este termine.
- **En borrador:** si el nuevo género o peso ya no encaja en la categoría, se retira al atleta de ella, previa
  confirmación. Si sigue encajando no pasa nada: corregir un peso de 40 a 41 kg no debe sacarlo de ningún lado.
- **Finalizado:** se permite y no se toca la inscripción. El torneo ya es historia y el niño puede crecer para
  los siguientes; la inscripción antigua no se revalida ni se borra.

**Confirmación en dos pasos, sin estado en el servidor.** La API no tiene popups: si el cambio retiraría al
atleta de alguna categoría y no viene `confirm_withdrawal=true`, responde `409` con la lista de categorías y no
cambia nada; repetida con el parámetro, aplica el cambio y borra esas inscripciones. La validación de
género y peso se extrajo de `create_registration` a `app/services/eligibility.py` para que la inscripción y la
edición usen una sola regla.

**Hueco conocido hasta la 0.6.0: llaves en torneos en borrador.** Hoy se puede generar una llave en un torneo en
borrador; si luego se retira a un atleta de esa categoría, la llave queda apuntando a un atleta que ya no está
inscrito. No se agregó un chequeo ni el borrado de la llave porque la 0.6.0 prohíbe generarla fuera de `en
curso`, con lo que ese caso desaparece (ver BACKLOG). Hasta entonces, no editar género o peso de atletas de
categorías con llave en un torneo en borrador.

**Club.** Solo cambia el nombre, que sigue siendo único (`409` si lo tiene otro club; el propio nombre no cuenta).

## 2026-10-25 — Búsqueda de atletas (0.4.0)

**Un parámetro `q` opcional en `GET /athletes`, usado también por el admin.** El admin llama a la misma función
que la API (`list_athletes`), que delega en `app/services/athlete_search.py`; así hay una sola definición de
"coincide". Sin `q` el comportamiento es el de siempre. Busca el texto *dentro* del nombre o del CI.

**Se filtra en Python, no en SQL, para ignorar las tildes.** `ILIKE` ignora mayúsculas pero no tildes, y la
extensión `unaccent` de Postgres no existe en SQLite. Se normaliza (NFD sin marcas combinantes, `casefold`) el
texto buscado y el de cada atleta: `perez` encuentra a `Pérez`, y como efecto colateral `nunez` encuentra a
`Núñez` (la `ñ` también se descompone). **Costo aceptado:** cada búsqueda carga todos los atletas en memoria;
con cientos o pocos miles es imperceptible. Si el volumen crece, la salida es una columna de búsqueda
normalizada en la base o `unaccent` en Postgres, no cambiar el contrato de la API.

**Fuera de alcance, por decisión:** buscar por club y un filtro "solo sin CI" (la lista ya omite "CI" en quien
no lo tiene).

## 2026-10-25 — `SECRET_KEY` corta: de aviso a error

Con `APP_ENV=production` o `staging`, un `SECRET_KEY` de menos de 32 bytes ahora impide arrancar, igual que
las credenciales por defecto: un aviso en los logs es fácil de pasar por alto. Es el endurecimiento que preveía
la entrada de la 0.2.0. Antes de desplegarlo hay que confirmar que las claves de Render (`dev` y producción)
miden 32 bytes o más; si no, el deploy queda caído hasta cambiarlas.

## 2026-10-26 — El servidor numera los rounds (0.5.0)

**El número de round lo asigna el servidor, no el cliente.** El backlog planteaba fijar el número solo en el
formulario del admin, pero el hueco estaba en la API: `round_number` era obligatorio y solo se rechazaba un
número repetido, así que se podía cargar el round 5 sin el 1 o dejar huecos, y el frontend externo habría
heredado el problema. Ahora `RoundScoreCreate` solo lleva `red_points` y `blue_points`, y `record_round`
asigna `rounds ya cargados + 1`; la respuesta (`RoundScoreRead`) sigue incluyendo `round_number`. Se
eliminó `DuplicateRound`, que ya no puede ocurrir. Sin capa de compatibilidad (estamos en `0.x`, y Pydantic
ignora el campo si alguien todavía lo envía). **Costo aceptado:** la restricción única
`uq_round_per_match` sigue siendo la red de seguridad si dos envíos simultáneos calculan el mismo número: el
segundo falla con un error 500 en lugar de un mensaje claro.

**No se agrega corrección de rounds ya cargados.** Era la decisión pendiente del backlog: se resolvió que
alcanza con el número fijo. Corregir un round obligaría a
reabrir el combate y a deshacer el avance del ganador, que es el cambio con más riesgo de dejar datos
inconsistentes; se reabre solo si el uso real lo pide.

## 2026-10-27 — Ciclo de vida del torneo, parte 1: el estado manda (0.6.0)

**Las inscripciones se cierran por el estado del torneo, no por la llave.** El backlog planteaba bloquear las
inscripciones de una categoría en cuanto tuviera llave. Se cambió por una regla única: `create_registration` y
`create_category` solo funcionan con el torneo en `draft` (409 si no). Motivo: las llaves solo se generan con el
torneo en curso (para que el sorteo sea un evento público, no algo que pasó a escondidas), así que una
categoría con llave ya tiene las inscripciones cerradas, y toda la lógica depende de un único dato. Cada estado
queda con un significado claro: `draft` = preparación (categorías, inscripciones, ediciones de género/peso con
retiro), `in_progress` = lista congelada, llaves y resultados, `finished` = resultados definitivos.

**Costos aceptados.** Una vez que el torneo pasa a «en curso» no se puede inscribir a nadie más, ni siquiera en
una categoría que todavía no tiene llave, y como no se vuelve atrás tampoco hay forma de reabrir las
inscripciones.
Si hace falta, más adelante se puede agregar «reabrir inscripciones» solo cuando no exista ninguna llave.

**El estado cambia con acciones, no con `PATCH`.** `POST /tournaments/{id}/start` (solo desde `draft`) y
`POST /tournaments/{id}/finish` (solo desde `in_progress`). Primero se probó un `PATCH {"status": ...}` que solo
dejaba avanzar, pero «fijar un estado» escondía condiciones previas en un endpoint genérico y permitía saltar de
`draft` a `finished`, un torneo que nunca se jugó. Con una acción por paso cada una tiene sus condiciones, sus
errores y su documentación. No se vuelve atrás: reabrir un torneo con llaves volvería a permitir categorías e
inscripciones. Repetir una acción responde 409. `status` salió del `PATCH` (cambio incompatible, aceptado en
`0.x`), que además rechaza campos desconocidos (422) para que un cliente viejo que mande `status` se entere en
vez de que se ignore en silencio. Todos los bloqueos de estado responden 409, el mismo código que usa editar un
atleta inscrito en un torneo en curso.

**Para qué existe `finished`.** Las condiciones de `finish` ya garantizan que no queda nada por jugar (toda
llave terminada, contando los `bye`, y toda categoría con 2 o más inscritos con su llave), así que no hace
falta «congelar» nada más: cargar rounds o generar llaves ya es imposible, y el nombre, la fecha y el lugar se
pueden seguir corrigiendo. Su efecto es comunicar que los resultados son **definitivos** (para el público y el
frontend externo, «en curso» = pueden cambiar) y liberar la edición de atletas, que ya no quedan atados a ese
torneo. Una categoría sin llave con 0 o 1 inscritos no bloquea el cierre (no hay nada que jugar).

**Dónde vive.** `require_tournament_status` y `require_all_matches_played` están en `app/api/lifecycle.py`,
junto a la API y no en `app/services/`, porque lanzan `HTTPException` (los servicios no dependen de FastAPI).

## 2026-10-29 — Ciclo de vida del torneo, parte 2: llaves y resultados solo en curso (0.6.0)

**Sortear y puntuar solo con el torneo en curso.** `create_bracket` y `create_round_score` exigen
`in_progress` (409 si no). Para las llaves, el motivo es que el sorteo sea un evento público y que el orden
quede forzado: primero se cierra la preparación (`/start`), recién después se sortea. Para los resultados es
una **red de seguridad**: con la regla de las llaves no puede haber combates en un torneo en borrador, y
`/finish` exige que todos los combates hayan terminado, así que hoy no hay forma de llegar a esa
respuesta por la API; se mantiene porque cuesta una línea, da un mensaje claro y protege datos que pudieran
venir de antes de esta regla. La comprobación va antes que las demás (después del 404), así que sobre un torneo
finalizado el mensaje es el del estado y no el de «el combate ya terminó».

**Cierra el hueco de la 0.4.0.** `PATCH /athletes` retira a un atleta de las categorías de torneos en borrador
sin mirar si tienen llave; como ahora un torneo en borrador nunca tiene llave, ese caso ya no puede ocurrir.

**Tests.** `generate_bracket` (`tests/conftest.py`) inicia el torneo si sigue en borrador y sortea la llave,
para que cada test no repita esa preparación; los tests que ya iniciaban el torneo a mano quedan como estaban.

## 2026-11-02 — Lista pública de inscritos en la API (0.6.0)

Mientras una categoría no tiene llave, lo útil para el público es saber quién está inscrito. Se agregó
`GET /categories/{id}/registrants` (público) y el campo `has_bracket` en `CategoryRead`. **Privacidad:** el esquema
`RegistrantRead` tiene **solo** `athlete_id`, `name` y `club`, nunca CI, fecha de nacimiento ni peso (hay menores; es
la misma regla que mantiene `GET /athletes` detrás de token), así que no hay forma de filtrar datos sensibles por
error; la consulta vive en `app/services/registrants.py`. Se descartó ampliar `GET /bracket` con una bandera
`generated` y la lista de inscritos: habría cambiado su contrato (hoy responde 404 sin llave, y eso está
documentado), habría vuelto opcionales los campos de la llave y mezclaba dos recursos. También se descartó que
`GET /registrations` respondiera datos recortados sin token: el mismo endpoint con dos formas según la autenticación
es fácil de romper. El costo es una llamada más en la página de categoría del frontend; si algún día pesa, se puede
sumar un endpoint agregado del detalle de categoría.

## 2026-11-10 — Listados de categorías e inscripciones siempre filtrados

**Revertida el 2026-11-12** (ver la entrada siguiente).

**Sin filtro no servían.** `GET /categories` y `GET /registrations` devolvían, sin parámetros, los datos de todos
los torneos de la historia: una lista que nadie necesita, que crece con cada torneo y que no se pagina. Ahora el
filtro es obligatorio, aunque rompa a quien llamaba sin él: dentro de `0.x` la API puede cambiar, y es mejor
cortarlo antes de que el frontend externo dependa de eso.

**Dos formas de exigirlo.** En categorías hay un solo filtro, así que `tournament_id` es un parámetro requerido:
FastAPI responde el 422 y `/docs` lo marca como obligatorio, lo que les sirve a los generadores de clientes. En
inscripciones vale cualquiera de los dos (`category_id` o `tournament_id`), y eso OpenAPI no lo puede expresar,
así que la comprobación está en el endpoint, con un mensaje en español. Se agregó `tournament_id` a inscripciones
para que «todos los inscritos de un torneo» no obligue a una llamada por categoría.

## 2026-11-12 — Filtros de los listados otra vez opcionales

**El filtro obligatorio rompió al frontend externo.** Al desplegar en `dev`, el admin del frontend de Kike llamaba a
`GET /registrations` sin filtro (para contar atletas por torneo y para el detalle de un torneo) y empezó a recibir
`422`; hubo que hacer rollback del servicio `dev` en Render. La decisión anterior asumía que todavía nadie dependía
del listado completo, y no era así.

**Se vuelve a la forma compatible:** sin filtros, los dos listados devuelven todo, como en la `0.5.0`. Se mantiene
el filtro nuevo `tournament_id` en inscripciones, que no rompe nada. Exigir el filtro sigue siendo la meta, pero en
tres pasos (expandir → migrar → contraer): ofrecer el filtro, que el frontend lo use, y recién entonces volverlo
obligatorio, avisando antes. Para el conteo de atletas por torneo el frontend necesita algo que hoy no existe (por
ejemplo, un conteo en el torneo); hay que resolverlo antes de contraer.

**Regla que queda:** `dev` es un entorno compartido con el frontend externo. Un cambio incompatible de la API se
acuerda con Kike antes de llegar a `dev`, no después.

## 2026-11-13 — Grado fijo del atleta y cómo se retira `belt_rank` (0.7.0)

**El grado pasa a ser un valor fijo** (`Grade`: `kup_10` … `kup_1`, `dan`), como pidió Abel: los grupos de grado
(Principiantes, Novatos, Avanzados) que vienen después necesitan comparar grados, y un texto libre («verde», «negro
1er dan») no se puede comparar. El orden del enum es el orden de los grados. Es obligatorio al crear un atleta,
aunque eso rompa a quien no lo mande: sin grado, el atleta no se podría ubicar en ningún grupo.

**`belt_rank` se retira en dos tiempos (expandir → contraer).** Dentro de `0.x` las migraciones solo agregan, para
poder volver a un tag anterior sobre una base ya migrada. Por eso la columna queda en la base: la API y el código ya
no la usan, y el modelo la llena con el valor del grado al crearlo o cambiarlo (la `0.6.0` la exige y la devuelve).
Los atletas que ya existían conservan su texto original. La columna se borra en la `1.0.0`.

**`grade` es nullable en la base y obligatorio en la API**, por la misma razón: si se vuelve a la `0.6.0`, esa versión
crea atletas sin grado. A los que ya existían la migración les asignó un grado al azar (decisión del usuario: hoy solo
hay datos de demo).

**Un campo que ya no existe se ignora** (no responde `422`): es como se comportaba la API con cualquier campo
desconocido, y cambiarlo ahora sería otro cambio incompatible sin un pedido real.

## 2026-11-14 — Solo API: se eliminaron las vistas HTML

Hasta la `0.6.0` el proyecto también tenía un panel admin y páginas públicas en HTML (Jinja2, con login por
sesión). Se eliminaron porque el frontend externo cubre las dos cosas y mantenerlas costaba en cada cambio de la
API. Si hiciera falta en una emergencia (por ejemplo, operar un torneo sin el frontend), el código está en el tag
`v0.6.0`: `app/web/`, `app/templates/`, sus routers y el `SessionMiddleware` en `app/main.py`, y las dependencias
`Jinja2` e `itsdangerous`. Hay que adaptarlo a la API de ese momento (por ejemplo, `grade` en lugar de `belt_rank`).

## 2026-11-16 — Estructura de categorías del torneo (0.8.0)

**Las categorías salen de una estructura del torneo, no se cargan a mano.** Abel quiere grupos de grado editables
(Principiantes, Novatos, Avanzados) y cada grado cubierto por un solo grupo. Los pesos y las edades dependen solo de
edad y género, nunca del grupo (así lo hacen el reglamento WT y la Copa Diamante). Entonces una categoría es una
combinación de grupo × género × división de edad × división de peso, y el torneo guarda solo esas tres listas.

**Grupos y edades se guardan como cortes.** Cada uno dice desde dónde empieza y termina donde empieza el siguiente,
así que no puede haber huecos ni solapes por cómo están guardados: la regla «cada grado en exactamente un grupo» se
cumple sola. Los pesos son límites superiores por edad y género; N límites dan N + 1 divisiones (la última es «más
de»). El último grupo siempre llega hasta Dan.

**Se edita la estructura entera de una vez** (`PUT`, en la parte 2), no grupo por grupo: mover un corte toca dos
grupos, y de a uno habría un momento con un grado sin grupo. Al guardar, las categorías se recalculan: las que
siguen correspondiendo conservan su `id` (y con él sus inscripciones y su llave), y las demás se crean o se borran.
Una categoría se identifica por grupo × género × edad × posición de su división de peso, así que cambiar un límite
de peso no le cambia el `id`. Se descartaron: crear categorías por lotes como filas de una tabla (los pesos se
repetirían en cada grupo y podrían diferir por error), validar la cobertura recién al iniciar el torneo (quedarían
estados a medias) y que cada categoría copiara su rango (los grupos dejarían de mandar).

**Las categorías históricas quedan como están.** Las de torneos anteriores se cargaron con texto libre y
color/negro; convertirlas obligaría a inventar a qué grupo iba «color». No tienen estructura ni se recalculan.

**Todo torneo nuevo nace con la estructura de la Copa Diamante** (la convocatoria real del club). Es la única
plantilla y es fija: no hacen falta plantillas editables con nombre (decidido 2026-11-18), porque cada torneo ajusta
la suya con el `PUT`. Las columnas viejas de la categoría (`age_label`,
`min_weight`…) se llenan desde la estructura, para que quien las lea no note el cambio, y `belt_group` (que sigue
en la API hasta que se retire, ver BACKLOG) se llena con negro solo en el último grupo, para poder volver a la 0.7.0.

**Festival es fijo** (pedido del club, 2026-11-16): es la primera división de edad, siempre presente, hasta 9 años
por año de nacimiento, y es una lista general por género, sin grupos de grado ni pesos. Las demás divisiones empiezan
en 10 años.

**La estructura se edita mientras el torneo está en `draft`, y el borrador es el propio torneo.** Al crear el torneo
se carga la plantilla; cada «Guardar» es un `PUT` que queda en el servidor, así que si el organizador sale y vuelve
(o cambia de dispositivo) encuentra lo último guardado. No hace falta una plantilla aparte adjunta al torneo. Lo que
todavía no se guardó lo puede conservar el frontend en el navegador, como comodidad, nunca como lo oficial. Cuando
exista «En preparación» (0.9.0), el `PUT` se limita a ese estado y la estructura queda fija al abrir inscripciones.

## 2026-11-22 — Pesos con un decimal como máximo

Las divisiones de peso van en décimas (`Hasta 48`, `48.1–55`), con los dos extremos incluidos: un peso con más
decimales (48.05) quedaría entre dos divisiones y no cabría en ninguna. Por eso todo peso que entra por la API
(atleta, categoría, límites de la estructura) admite como máximo un decimal, y con más responde `422` en vez de
redondear en silencio.

**Sigue siendo `float`, no `Decimal`:** Pydantic serializa `Decimal` como string en el JSON (`"48.1"`), lo que
cambiaría el contrato de `weight_kg`, `min_weight` y `max_weight`; y con un solo decimal el error de `float` no se
nota (el mínimo de cada división ya se redondea a décimas).

**Solo en los schemas de entrada:** los `*Read` también validan lo que devuelven, y un peso con más decimales
guardado antes de esta regla haría fallar la lectura con un 500. Los datos existentes no se tocan.

## 2026-11-23 — `category_mismatch` revisa edad y grado

**Edad por año:** edad = año del torneo menos año de nacimiento (Art. 4 WT), no por fecha exacta; así nacer el 31-dic o
el 1-ene del mismo año da el mismo resultado.

**Categorías históricas sin revisar edad ni grado:** su `min_age`/`belt_group` los cargó el admin a mano y no hay
grupo de grado contra el cual comparar; solo se revisan género y peso, como antes.

**Atleta sin grado no encaja:** solo ocurre con datos de la 0.6.0; en una categoría con grupo no se puede saber si
corresponde, y fallar es mejor que aceptar en silencio.

## 2026-11-25 — Las categorías se distinguen por su grupo; `belt_group` sale de la API (0.8.1)

**Principiantes y Novatos se veían idénticas.** Con la estructura de la 0.8.0 dos categorías de la misma edad, género
y peso solo difieren en el grupo de grado, pero la API no lo decía. Ahora la categoría trae `grade_group_id`,
`grade_group_name` y `name` (nombre completo, listo para mostrar), y `GET /categories` filtra por grupo, género y
si tiene inscritos. Los `detail` de `409` que nombran categorías usan `name`.

**`belt_group` sale de la API.** Con el grupo, «color/negro» sobra y confundía: no es lo que separa las categorías.
Es un cambio incompatible, pero la 0.8.0 se había publicado un día antes y esto la completa: se publica como 0.8.1 y
no como minor, por decisión del usuario.

**La columna `categories.belt_group` se queda**, porque dentro de `0.x` no se borran columnas y la 0.8.0 todavía la
lee (hay que poder volver a ese tag). Se borra en la 1.0.0 (ver BACKLOG).

**En las categorías históricas el cinturón va dentro de `name`:** no tienen grupo y `belt_group` es el único dato que
separa las de color de las de cinturón negro; sin él en el nombre, esas categorías se verían iguales.

## 2026-11-26 — Bases vaciadas y fuera el soporte de datos viejos

**Los datos viejos no servían.** El 2026-11-26 se vaciaron todas las bases (local, `dev` y producción) y se recargaron
con la versión actual (`scripts/reset_data.py`). Ya no hay atletas sin grado, categorías sin estructura ni torneos
anteriores a la 0.8.0.

**Se borró lo que solo cuidaba esos datos**, porque cada rama y cada test de compatibilidad costaba en cada cambio:
las columnas `athletes.belt_rank` y `categories.belt_group` y el enum `BeltGroup`, las categorías históricas con sus
ramas (el `404` de `category-structure` por torneo sin estructura, revisar solo género y peso, el cinturón dentro de
`name`) y el caso «atleta sin grado». `athletes.grade` y `categories.age_division_id` pasan a ser obligatorias.

**Es la única excepción a «dentro de `0.x` las migraciones solo agregan»** (migración `e5c7a3f90b18`). La regla sigue
para lo que venga. Consecuencia: sobre una base migrada ya no se puede volver a un tag ≤ 0.8.1.

## 2026-11-26 — Ciclo del torneo de la 0.9.0: un solo camino, fecha límite y peso oficial en la inscripción

Spec en `CHANGELOG.md` (0.9.0-alpha.1 y 0.9.0; estuvo en `docs/BACKLOG.md` hasta liberarse). Lo no obvio:

**Siempre se pasa por el Pesaje.** `start` solo funciona desde Pesaje. Con un atajo desde Inscripciones abiertas habría
dos caminos y el pesaje (con sus descalificaciones) se podría saltar sin querer. Para cerrar antes, el admin usa «Pasar a Pesaje»
(`close-registration`), que pone la fecha límite en ahora. Es una acción explícita como `start` y `finish`, deja en
la base cuándo se cerró de verdad, y así el `PATCH` de la fecha límite acepta solo fechas futuras.

**La fecha límite es obligatoria para abrir y se mueve solo hasta que vence.** Moverla después reabriría
inscripciones con la lista ya publicada y pesajes cargados; el estado solo avanza, como desde la 0.6.0.

**La fecha límite cae antes del día del torneo, contado en UTC.** El torneo tiene solo fecha, sin hora ni zona, y la
fecha límite se guarda en UTC; comparar en UTC evita guardar la zona del torneo (en Bolivia el tope es las 19:59 de la
víspera, sin problema porque el pesaje va antes del torneo). La regla vale solo mientras la fecha límite se puede
mover: después es historia, y un torneo postergado tiene que poder cambiar su fecha.

**Pesaje calculado, no guardado.** El torneo entra en Pesaje cuando vence la fecha: el estado se calcula al leer, con
una función pura del torneo y la hora. Sin cron ni escrituras al leer.

**El peso oficial vive en la inscripción.** Cada inscripción guarda sus pesajes y si quedó descalificada. El
`weight_kg` del atleta sigue siendo el peso declarado: pisarlo borraría el historial de cada torneo y chocaría con la
regla de retiro al editar un atleta (2026-10-24).

**Oculto sin token, todo con token, en los mismos endpoints.** Sin token no se ven los torneos en preparación ni la
lista de inscritos antes del Pesaje; con token se ve todo. El token protege la API, no decide qué muestra la vista
pública: esa vista nunca los muestra, haya sesión o no (regla del frontend). No contradice 2026-11-02 («el mismo
endpoint con dos formas es fácil de romper»): la forma de la respuesta es la misma, solo cambia qué filas se ven.

**Pesaje sin tolerancia.** No se aplican los 100 g del Art. 9 de WT. Si el primer pesaje no entra, el admin elige
segundo pesaje o descalificación; si el segundo no entra, queda descalificado.

**`start` cierra el pesaje.** Los `pending` pasan a `no_show` (no se presentaron) y los que quedaron sin decidir
(`failed_first`, `second_allowed`) a `disqualified`: pesaron fuera de la categoría y no pasaron un segundo pesaje. `start`
devuelve a los `no_show` para que el frontend los muestre.

**El pesaje se puede reiniciar mientras el torneo está en Pesaje.** `DELETE /registrations/{id}/weigh-in` vuelve la
inscripción a `pending` y borra los pesos, para corregir un tipeo (decisión del usuario). Tras `start` ya no.

**El estado del pesaje es público desde el Pesaje; los kilos nunca.** `GET /categories/{id}/registrants` suma
`weigh_in_status`, pero los pesos solo salen con token (hay menores). En público tampoco se ve que alguien no entró en
el primer pesaje: `failed_first` y `second_allowed` se muestran como `pending` hasta que haya resultado (habilitado o
descalificado). «Descalificado» sí se ve: es el resultado final del pesaje, y desde `start` la llave lo muestra igual,
perdiendo sin pelear.

**Editar el peso declarado sigue dando 409 si deja de encajar.** En Pesaje o En curso el atleta no puede cambiar su
`weight_kg` a uno que no encaje en su categoría, aunque el peso oficial ya sea el del pesaje. Se dejó como estaba por
YAGNI.

**La migración `a7c2e41d9b35` deja en `pending` las inscripciones de torneos en curso o finalizados.** No se convierten
a `cleared`: no hay datos reales (producción vacía desde 2026-11-26, `dev` se recarga con el seed).

**Los descalificados van en la llave y no ganan nada.** El sorteo los empareja primero con habilitados, para que el
descalificado pierda contra alguien que sigue. Entre dos descalificados no avanza nadie (se descartó que avance uno
al azar: un descalificado aparecería en rondas siguientes). Si todos quedan descalificados, no hay ganador ni puntos.

**Festival sin llaves; exhibición armada a mano (0.10.0).** Festival es solo una lista de varones y otra de damas:
los combates se organizan en persona y no se registran (Abel, 2026-11-26). Todos llevan oro y cada niño suma 7 al
ranking, como un oro. Las llaves de
exhibición se arman a mano con atletas elegidos por el organizador, varias por torneo. A exhibición solo van los que
se quedaron sin pelea; no suma al ranking, porque ya sumaron su punto de «sin pelea».

**`start` sortea todas las llaves, con 2 o más inscritos y salvo Festival.** Con el sorteo en `start` se acaba el
`POST /categories/{id}/bracket` (`405`): una sola acción, un solo momento, y nada que olvidar. Festival no tiene llave
(`is_festival` en la categoría para que el frontend no deduzca nada).

**El sorteo de la primera ronda, por prioridades.** (1) Los byes van a habilitados, primero a los de los clubes con más
habilitados; (2) cada descalificado se empareja con un habilitado y solo los que sobran se enfrentan entre sí; (3) entre
habilitados, el mínimo de choques de club; (4) el resto, al azar. Un método greedy alcanza: ordenar por club y emparejar
el i-ésimo con el i-ésimo + m/2 da el mínimo posible de choques (solo el club más grande puede pasarse de la mitad).

**`walkover` y `no_contest` son estados distintos de `finished`.** `walkover` es ganar sin pelear y `no_contest` es no
haber combate ni ganador. Decisión del usuario: el frontend no deduce nada mirando ganadores nulos o lados
descalificados. Cada combate además trae `athlete_red_disqualified` y `athlete_blue_disqualified`.

**Un descalificado con pase directo queda `no_contest`, con un solo lado.** Se sigue de «un descalificado no gana
nada»: el bye no puede darle un ganador. Su rival de la ronda siguiente gana por `walkover` (cascada). El sorteo evita
esto: da los byes a habilitados mientras haya.

**Las llaves no se re-sortean.** YAGNI, decisión del usuario: si un inscrito cambia, la llave sorteada queda como
está (con el torneo en curso las inscripciones ya están cerradas).

**Un torneo ya en curso antes de esta versión, con categorías sin llave, no tiene cómo sortearlas.** No se migra:
producción está vacía y `dev` se recarga con el seed.

## 2026-11-29 — Podio, ranking, exhibición y retiro de la 0.10.0

Spec en `CHANGELOG.md` (0.10.0) y `docs/API.md`; estuvo en `docs/BACKLOG.md` hasta liberarse. Lo no obvio:

**Bronce sin semifinal real del campeón.** La regla de Abel es «el semifinalista que perdió con el campeón». Si el
campeón pasó la semifinal por bye o porque su rival quedó descalificado, el bronce es el que perdió peleando la otra
semifinal (decisión del usuario): así una llave de 3 tiene tres medallas, como se espera en la mesa. Un descalificado o
el que no se presentó nunca lleva medalla, por la misma razón por la que no gana combates.

**Solo lleva medalla quien peleó (plata y bronce).** Decisión del usuario, que generaliza lo anterior: «perdió peleando»
es el lado perdedor de un combate `finished`. La plata es quien perdió peleando la final; con la final `walkover`, quien
perdió peleando la semifinal del campeón (esa fue la final real). El bronce, quien perdió peleando la semifinal del
campeón si no quedó como plata, o si no, la otra semifinal. Así, si dos habilitados se cruzan en una semifinal de una
llave de 8 y la otra queda `no_contest`, hay oro y plata y ningún bronce; y quien se retira nunca desplaza a quien peleó.
Un campeón cuyos rivales se retiraron todos sigue siendo «sin pelea» (no peleó ningún combate).

**El retiro reusa `walkover`, con `Match.forfeited_athlete_id`.** Un atleta que no se presenta es «ganó sin pelear», que
es lo que ya significa `walkover`: avanza igual, sin rounds, y la cascada con `no_contest` ya funciona. Un estado
nuevo habría obligado a tocar cada lugar que lee `FINAL_MATCH_STATUSES` y a los clientes, y no se renombra lo publicado.
La columna nueva distingue el W.O. por retiro (deshacible, con el ausente a la vista) del automático (nulo). Deshacer
solo se permite si el combate siguiente sigue `pending` y sin rounds: después, el ganador ya peleó y no se puede
retroceder sin perder resultados.

**Puntos guardados en el torneo, editables solo en `draft`.** Decisión del usuario: cada torneo puede usar otra tabla,
pero se fija antes de abrir inscripciones, como la estructura de categorías, para que el ranking no cambie de reglas
con el torneo andando.

**Ranking público y en vivo.** Se calcula al pedirlo (no se guarda) y se muestra desde `in_progress`, sumando cada
medalla apenas se define. Lo pide la vista pública, y el frontend deja de calcularlo él mismo.

**Las llaves de exhibición se borran solo sin rounds cargados.** Sirve para corregir una llave mal armada; con
combates jugados ya hay un resultado que se perdería. Sin borrar, una llave equivocada bloquearía `finish` hasta jugarla.

**`tournament_id` en todas las llaves y 2 rounds fijos en exhibición.** Una llave de exhibición es un `Bracket` sin
categoría, así que el torneo ya no se alcanza por `bracket.category.tournament`: toda llave guarda su `tournament_id`
(la migración lo completa desde la categoría). Sin categoría no hay `rounds_to_win`: las de exhibición se ganan con 2
rounds (`Bracket.rounds_to_win`). En la base `tournament_id` queda opcional (el código siempre lo llena) porque las
migraciones de 0.x solo agregan columnas opcionales.

**El campeón sin pelea suma solo «sin pelea», no oro.** Es el sentido del punto aparte: sin combates ganados, no
vale lo mismo que un oro. En el ranking, los oros son los de `without_fight == false`.

**`brackets.category_id` opcional es una excepción a «las migraciones solo agregan».** Es lo que permite una llave
sin categoría, pero el código ≤ 0.9.0 no sabe leer esas llaves: para volver a ese tag hay que correr el downgrade de
`d4b7e2a9c561`, que las borra. Ver `.claude/rules/migraciones.md`.

## 2026-11-30 — Medallas con retiros y descalificados (0.10.0)

Decisión del usuario, consultada con el organizador, antes de liberar la 0.10.0. Reemplaza lo de 2026-11-29 sobre
quién lleva medalla, qué es «sin pelea» y cómo puntúa; el resto de aquella entrada sigue. Spec en `docs/API.md`
(Podios, Ranking de clubes). Lo no obvio:

**Con llave, los descalificados no cambian los puntos.** El campeón de una llave suma `points_gold` aunque todas sus
victorias hayan sido por descalificados: llegó a ser campeón de una llave. Solo el único inscrito de una categoría sin
llave suma `points_without_fight`. Antes «sin pelea» decidía el ranking; ahora solo decide quién es candidato a
exhibición, y el ranking mira si la categoría tiene llave.

**El retiro en la final conserva la plata.** El finalista que no se presenta a la final llegó a ella peleando; quitarle
la plata premiaba a quien no estaba. En una semifinal, en cambio, quien se retira no lleva bronce: la medalla pasa al
que perdió peleando la otra semifinal. Un descalificado del pesaje nunca lleva medalla ni llega a la final.

**El retiro en semifinal da bronce si no hay otro.** Si nadie perdió peleando una semifinal (por ejemplo, llave de 3
con pase directo del campeón y retiro en la otra), el que se retiró lleva bronce: pasó el pesaje, a diferencia de un
descalificado (decisión del usuario).

**«Sin pelea» no incluye ganar por retiro.** El campeón al que un rival no se presentó sí tenía un rival real: no es
candidato a exhibición. Lo es quien solo ganó por pases directos o walkovers automáticos (descalificados o cascada).
Por eso `Match.forfeited_athlete_id` es lo que distingue un retiro de un walkover automático en `category_medals`.

**La exhibición sigue sin sumar.** Ahora el campeón de una llave por descalificados ya suma 7 como oro: la exhibición es
para que pelee, no un segundo resultado, y sumarla premiaría dos veces la misma categoría.

## 2026-12-01 — Orden del backlog: el día del evento antes que las cuentas

Refinamiento con críticos, dos propuestas de orden que debatieron, investigación de reglas WT y productos (Smoothcomp,
JudoManager, MartialMatch) y una docena de repos abiertos (evroon/bracket, CourtHive/TMX, Kendo Tournament Manager,
Kyorbit, JudoShiai…). Las notas completas quedaron fuera del repo.

**El día del evento va antes que Firebase.** El admin ya carga las inscripciones y eso funciona; lo que no existe es
operar el gimnasio (áreas, cola, llamado, inspección, hora estimada). Todos los análisis coincidieron, y la próxima
Copa está a unos 6 meses: hay tiempo para las dos cosas en ese orden.

**Las fases del combate van en un campo aparte de `status`.** `status` dice el resultado y ya es contrato del
frontend; mezclar «llamado» con `walkover` obligaría a que podio, ranking y `finish` distingan terminado de en curso
por todos lados. «En combate» lo marca el primer round cargado y «terminado» es el `status` final: solo se guardan
`called` y `ready`, más una marca de inspeccionado por lado (como la sala de llamado de WT, Art. 10). `ready` se
cumple solo con los dos lados inspeccionados: no es un paso que alguien marque.

**Sin marcador en vivo ni botón «iniciar combate».** La mesa carga cada round al terminarlo (lo que muestran los
documentos para Abel). El marcador en vivo que traía la sesión de la pantalla pública se quita al integrarla. Sin
botón «iniciar», no hay hora real de inicio: la hora estimada se corrige con la hora real de fin.

**La hora estimada se calcula, no se guarda.** Hora de inicio de los combates (un campo del torneo, editable hasta
iniciarlo, para que las horas se vean desde el sorteo) + duración de los combates anteriores de su área, corregida
con la hora real de fin del último terminado: así reordenar no la deja vieja. Una sola duración por torneo (10 min;
WT da 10 a 12 con entrada y salida); por categoría sería YAGNI.

**La cola de un área va por fase de la llave**, no categoría por categoría: primero los combates de la primera fase
de todas sus categorías, después la siguiente. Así nadie pelea dos combates casi seguidos.

**Roles sin Firebase.** Son pocas personas a las que el admin crea el usuario; una tabla de usuarios con uno o más
roles, independiente de quién emite el token, hace que Firebase después solo cambie cómo se verifica la identidad.

**Un atleta que ya existe se vincula, no se reclama.** Con las cuentas, si un padre carga un CI que ya está, la API lo
rechaza y el organizador vincula el atleta a la cuenta. Reclamarlo solo con el CI dejaría que cualquiera que lo sepa
se apropie de un menor.

**Un round empatado sigue siendo 422.** Decisión del usuario: la mesa carga la diferencia.

## 2026-12-03 — Respuestas de Abel a los documentos del día del evento, roles, cuentas y poomsae

Abel respondió los cuatro documentos de `para-abel/` con audios. Lo que cambia el backlog:

**El área la elige el admin por categoría.** Abel quiere decir «infantiles al área 1, mayores al 2» y no mover
combates de a uno. El área es un atributo de la categoría que se asigna de a muchas (por división de edad, género o
sueltas); el reparto automático queda solo para las que no tienen.

**Dos mesas distintas.** La de inspección es una sola para todas las áreas; cada área tiene su mesa de control, que
llama a los atletas y carga los rounds. El rol de mesa de control no se ata a un área (el frontend filtra): atarlo
sería configuración que nadie pidió.

**Premiación ve lugares, no solo medallas.** Al perder, cada competidor pasa a recibir medalla o certificado según
hasta dónde llegó. Se calcula el lugar de cada uno al quedar eliminado y se marca lo entregado; el podio de un solo
bronce y el ranking no cambian.

**Corregir, hasta 30 minutos.** Es el plazo de los reclamos del jefe de Kwan. Un campo del torneo, editable en `draft`.

**Correos con Brevo, solo al cerrar inscripciones.** Abel pide la lista de inscritos de cada cuenta y una copia al
organizador. Brevo da 300 por día gratis y alcanza con un correo por cuenta; Resend da 100 y exige dominio propio.
Correos por cada inscripción no los pidió nadie.

**Poomsae: un puntaje final y sin empates.** Los pulsadores del club ya promedian jueces, formas y desempate, así que
la API rechaza un puntaje repetido en la categoría en vez de modelar desempates. El competidor solo en su categoría
necesita un mínimo por grupo de grado para cada medalla, porque así lo pide el reglamento y cambia con él.

## 2026-12-04 — Fábrica: PRs a `dev`, esqueleto en serie y carriles en paralelo

El usuario pidió implementar todo el backlog sin estar presente. Dos agentes propusieron cómo, uno a favor del
paralelismo y otro de la serie; el consenso está en la skill `fabrica`.

**Nada directo a `dev`.** Cada bloque va en su rama y su PR, y el CI corre SQLite y Postgres en el PR (antes solo en
el PR a `main`, así que los bloqueos de fila de la 0.10.1 y las migraciones no se probaban hasta el final). El CI
además exige una sola cabeza de Alembic y `alembic check`.

**Esqueleto en serie, carriles en paralelo.** Lo que toca `app/models.py`, `app/schemas.py` o `alembic/` va en un PR
por versión antes que el resto: la cadena de migraciones es lineal y dos carriles que la tocan chocan. Después, hasta 3
carriles con archivos de `app/` disjuntos; se mergean de a uno y los demás se rebasan.

**Pruebas al azar sin mirar el código.** El simulador y el oráculo no importan `app`; cada bloque les suma sus acciones
e invariantes. Hypothesis queda en `requirements-dev.txt`, fuera de la imagen de producción.

**Detalles que no son de negocio y se decidieron sin preguntar:**
- La cola tiene solo combates con algún atleta por definir o definidos; los byes no entran. Llamar a uno sin los dos
  atletas da 409. Reordenar recibe exactamente los pendientes del área (422 si no coinciden).
- «Carga» de un área = sus combates `pending` sin rounds. No se puede borrar la última área (409).
- `called` y la marca de inspeccionado se deshacen mientras el combate no tenga rounds.
- Si un combate termina antes de lo estimado, los siguientes también se adelantan. Sin hora de inicio de los combates,
  la hora estimada es nula.
- El admin del `.env` sigue siendo superadmin; las llaves de exhibición las arma el admin; las contraseñas del equipo se
  guardan con hash (dependencia nueva).
- «El combate siguiente ya se peleó» = tiene rounds o está terminado. `finish` cierra las correcciones.
- Atleta «parecido»: mismo nombre normalizado (sin tildes ni mayúsculas) y misma fecha de nacimiento.
- Poomsae usa las mismas divisiones de edad y grupos de grado de la estructura del torneo.
- Firebase solo necesita el id del proyecto para verificar tokens (claves públicas de Google); Brevo necesita su
  clave en el entorno, y sin ella los correos quedan en la bandeja.

**Reglas de la cola que faltaban (tablas de casos de la 0.11.0), decididas con el usuario:**
- Orden por fase: la ronda se alinea desde la primera (la 1.ª ronda de todas las categorías del área, después la 2.ª…),
  no desde la final. Dentro de una ronda, orden de categoría y después `slot`.
- Borrar un área: sus combates terminados quedan sin área; antes de iniciar, sus categorías quedan sin área y se
  reparten al iniciar; los `called` y `ready` se mueven conservando la fase y las marcas.
- Cambiar el área de una categoría mueve solo sus pendientes: el que ya está en combate termina donde está.
- La asignación de a muchas combina los filtros (`age_division_id`, `gender`) con «y».
- Mover un combate lo deja al final del área de destino; la posición se ajusta reordenando. Un `called` o `ready`
  se mueve conservando la fase y las marcas, como al borrar un área.
- Un round se carga aunque el combate no haya sido llamado.

**Decisiones del usuario del mismo día:** el correo sale al vencer la fecha límite sin cron (un vigilante en el
proceso que revisa al arrancar y cada minuto; el disparo por request se reemplazó por la revisión al arrancar, ver
2026-12-09 «Reglas de la 0.13.0»); el motivo de la victoria
es lo mínimo (puntos, retiro, descalificación); el login actual convive con Firebase; poomsae no entra a la cola.

## 2026-12-04 — Simulador: el sorteo se fija desde el test

`start` sortea las llaves con `random.Random()` sin semilla, así que una semilla del simulador no repetiría el torneo.
`tests/simulation/test_simulation.py` parchea `generate_bracket` de `app.api.tournaments` para pasarle un `rng`
sembrado. Es la única importación de `app` fuera de constantes y no afecta al oráculo: el driver y los invariantes solo
ven el JSON de la API. La alternativa (una semilla configurable en la app) metería código de pruebas en producción.
La suite diaria corre la semilla 1 y las de regresión (`regression_seeds.txt`); el CI, 100 (`SIM_SEEDS`).

## 2026-12-04 — Modo caos con Hypothesis; bloqueo de filas contra requests repetidos

**Modo caos (`tests/chaos/`).** Un organizador desordenado: una máquina de estados de Hypothesis
(`RuleBasedStateMachine`) que mezcla acciones legales e ilegales para el estado del torneo, mueve el reloj y repite
requests. Tras cada paso revisa: ningún `5xx`; `detail` en texto y sin valores de enum crudos; el código esperado para
el estado (un `2xx` de una acción ilegal es una transición ilegal); un `4xx` no cambia la base; y los invariantes de
`tests/chaos/invariants.py`. Por qué Hypothesis y no un script con semilla: achica sola la secuencia que falla a la
mínima, y la reproduce. Por qué no un agente LLM: no es reproducible y cuesta por corrida (2026-09-11). Cada ejemplo
arranca en un estado al azar con atletas inscritos: empezando siempre en `draft`, casi ninguno salía de ahí. Las reglas
que deciden el resultado esperado están reescritas en `tests/chaos/rules.py`, no importadas de `app`
(`.claude/rules/tests-aleatorios.md`); de `app` solo se importan los modelos, para leer la base. Necesita Postgres (las
carreras no existen en SQLite): en SQLite se saltea y corre en el job `pytest-postgres` del CI.

**Requests simultáneos.** Contra Postgres, 8 copias del mismo request a la vez: `start` respondía `500`
(`IntegrityError` al sortear dos veces la misma llave), y el pesaje y `finish` se aceptaban más de una vez. Las
escrituras que revisan un estado antes de cambiarlo bloquean la fila con `SELECT ... FOR UPDATE`: el torneo en las
acciones del ciclo y al inscribir (`lock_tournament_or_404`), la inscripción en el pesaje y el combate al cargar un
round o registrar (o deshacer) un retiro. El segundo request espera al primero y ve el estado nuevo: `409`. SQLite
ignora el bloqueo, por eso estas pruebas se saltean sin Postgres. También bloquean el torneo `PATCH` del torneo, la estructura de categorías, la exhibición (crear y borrar) y borrar una inscripción. Orden fijo para no crear esperas cruzadas con `finish`: primero el torneo y después el combate. El pesaje también bloquea el torneo antes que la inscripción (2026-12-18): bloqueando solo la inscripción, un pesaje que leía el torneo todavía en `weigh_in` mientras `start` corría guardaba `cleared` y `start`, que había leído la inscripción en `pending`, lo pisaba con `no_show` (`test_weigh_ins_while_the_tournament_starts_no_confirmed_weigh_in_ends_as_no_show`). Los pesajes de un torneo quedan en fila; cada uno dura milisegundos. Todo endpoint nuevo que revise un estado antes de
escribir tiene que bloquear igual.

**Con inscritos, la fecha del torneo no pasa a otro año (`409`).** Primer hallazgo del caos: la edad se cuenta por el
año del torneo, y mover la fecha a otro año (permitido para un torneo postergado) dejaba a todos fuera de su división
de edad sin que nadie lo revisara. Se rechaza con inscritos, en cualquier estado; dentro del mismo año se sigue
pudiendo mover.

## 2026-12-04 — Cola de áreas: detalles de la 0.11.0

Detalles técnicos que las tablas de casos no decían:

- Un área se borra con su categoría entera: si la categoría tenía combates en el área, su `area_id` pasa al área
  destino; las que solo tenían esa área asignada y ningún pendiente quedan sin área.
- Asignar `area_id` `null` con el torneo en curso solo cambia la categoría: sus combates se quedan donde están.
- Los pendientes que pasan al cambiar el área de una categoría salen de varias colas a la vez en el orden (área, número).
- `category_ids` vacío cuenta como ausente: solo con él (sin filtro) es `422`; con un filtro, se usa el filtro.
- La cola se lee con `ScheduledMatchRead`; `estimated_start_at` lo llena la hora estimada cuando se integre.

## 2026-12-04 — Reglas de la 0.12.0: roles, correcciones, abandono y premiación

Lo que el backlog no decía al escribir las tablas de casos de la 0.12.0 (`BACKLOG.md`), confirmado el mismo día.

**Decisiones del usuario:**
- El rol pesaje también hace el segundo pesaje y la descalificación por peso: es la misma mesa y la misma balanza.
- Un abandono o una lesión con rounds cargados cuenta como perdido peleando: el combate queda `finished` (no
  `walkover`, que en el contrato es «ganado sin pelear»), con `forfeited_athlete_id` del que abandona, y puede llevar
  bronce o plata con la regla del podio de siempre.

**Recomendaciones aceptadas:**
- «Quién» se guarda en los rounds, el retiro, abandono o descalificación, las correcciones y las entregas de
  premiación. El pesaje, el llamado y la inspección no (guardar quién pesó sigue en «Más adelante»).
- Los usuarios del equipo son del sistema, no de un torneo. Con token de un rol que no es `admin`, las lecturas de
  token opcional responden como sin token.
- La mesa de control también deshace un retiro (su error del momento, con la condición de siempre sobre el combate
  siguiente); lo demás se arregla con una corrección del admin.
- Una corrección reemplaza el resultado entero (rounds, motivo y ganador si no es por puntos), no un round suelto
  (descartado). Si cambia el ganador, su lado en el combate siguiente vuelve a «sin inspeccionar». `finished_at` no
  cambia: el plazo corre desde el resultado original, si no cada corrección lo alargaría.
- La descalificación que marca la mesa reusa `POST /forfeit` con `win_method: disqualification`; no toca la
  inscripción ni el pesaje, solo pierde ese combate.
- Premiación: quien no se presentó lleva el lugar de la ronda donde quedó eliminado; los descalificados del pesaje no
  tienen lugar ni entrega; Festival tiene lugar nulo pero se marca la entrega (todos reciben); la exhibición no entra.
- El acta lleva los campos de su tabla, con token (mesa de control, premiación y admin), y solo de categorías.

## 2026-12-09 — Premiación: lugar provisional, entrega que no se revierte y desmarcar

Detalles de la premiación (0.12.0) que las tablas no decían; son técnicos y de bajo riesgo, y se pueden revisar.

- **Se puede marcar la entrega con un lugar provisional.** Quien perdió una semifinal es 3–4 hasta que se define la final y
  ya tiene lugar, así que se le puede entregar lo suyo desde ese momento: la mesa no espera a que termine la categoría.
- **La entrega no se revierte si el lugar cambia después.** Marcar guarda hora y quién; si el lugar se afina (3–4 pasa a 3
  o 4) o el podio se corrige, la marca queda. Cambiar lo entregado es decisión de la persona, que ve el lugar nuevo.
- **`DELETE` funciona con el torneo `finished`**, igual que `PUT`: un error de la mesa se arregla mientras se pueda leer
  la premiación (`in_progress` o `finished`); antes de empezar, `409`.
- Los `PUT` y `DELETE` calculan los lugares solo de la categoría de la inscripción, no del torneo entero.

## 2026-12-07 — SSE de la pantalla en vivo que escala (0.11.0)

**Una foto por versión y los eventos por par de versiones.** Cada commit del proceso sube un contador en memoria; la foto
de un torneo se arma una vez por versión y los eventos (`snapshot` o `area`) una vez por par (versión previa, nueva),
ya serializados y compartidos por todos los clientes. Cada torneo recuerda las últimas 8 fotos: un cliente cuya foto
previa ya no está recibe el `snapshot`. Vale solo con **un proceso** (un worker de uvicorn); con varios, el contador
saldría de la base. Un `GET /live` de un id inexistente no se guarda (no se puede llenar la memoria con ids).

**El SSE se escribe a mano, sin `EventSourceResponse`, y no hay un sondeo por cliente.** Con 300 clientes medidos
en local, el envoltorio de FastAPI (modelo por evento, ping y checkpoints por cliente) y un hilo por cliente para armar
la foto gastaban 3 a 4 veces más CPU que lo que hace falta: un `StreamingResponse` con el evento ya codificado a bytes,
una sola tarea que mira el contador cada 0,2 s para despertar a los que esperan, y una sola tarea que arma la foto
mientras el resto la espera (de ~28 % a ~7 % de un núcleo). Se descartó un evento de asyncio notificado desde el
commit (hilo del pool) porque el sondeo compartido ya cuesta casi nada.

**Sin marcador en vivo**, como pidió la decisión del 2026-12-01: el combate en curso es el que ya tiene rounds.

**Carga medida y CPU del día del evento.** `scripts/load_test_live.py` (300 clientes SSE, un round por segundo, base
SQLite local): p95 del pedido al cliente de 0,36 s sin límite de CPU (el servidor usa ~7 % de un núcleo), 0,73 s a 0,3
CPU y ≈3 s a 0,1 CPU emulada. El objetivo (p95 < 1 s) no se cumple en el plan gratis: el día del evento el servicio
necesita **al menos 0,5 CPU** (plan pago de Render), junto con no poder dormirse. Es una cota pesimista (clientes y
servidor comparten máquina) y mide solo el stream.

## 2026-12-09 — Correcciones y abandono: detalles técnicos de la 0.12.0

Detalles que las tablas de casos no decían:

- **Orden de las comprobaciones de una corrección:** resultado corregible y plazo (`409`), después el cuerpo (`422`) y
  al final el combate siguiente ya peleado (`409`). Con varios errores a la vez gana el primero.
- **Una corrección por abandono o descalificación** (`withdrawal`/`disqualification`) deja `forfeited_athlete_id` en el
  lado que no es el ganador y `result_recorded_by` con el admin; una corrección por puntos los borra (`recorded_by` de
  los rounds nuevos es el admin que corrigió). Sin rounds queda `walkover`; con rounds, `finished`, igual que `forfeit`.
- **Deshacer un retiro cuyos rounds ya dan `rounds_to_win` a un lado** es `409`: puede pasar tras una corrección
  `withdrawal` con el ganador ganando por puntos, y volver a `pending` dejaría un combate decidido sin terminar.
- **Si el ganador cambia, el lado reemplazado en el combate siguiente vuelve a «sin inspeccionar»** y un siguiente
  `ready` pasa a `called` (queda el otro lado inspeccionado).
- **Los permisos por rol viven en `PERMISSIONS` (`tests/permissions.py`) y en `require_roles` (`app/auth.py`); la tabla del backlog manda.** Los endpoints nuevos guardan su `username`.

## 2026-12-09 — Esqueleto de la 0.13.0: tokens de Firebase con PyJWT, rutas de la cuenta y bandeja de correos

Decisiones técnicas del esqueleto; las de negocio que faltaban están en «Reglas de la 0.13.0».

**El ID token de Firebase se verifica con PyJWT + `cryptography`.** PyJWT ya estaba (el login actual) y su
`PyJWKClient` baja y cachea el JWKS de Google; solo suma `cryptography` para `RS256`. `google-auth` arrastra
`requests`, `rsa`, `pyasn1` y `cachetools`, y `firebase-admin` además el cliente de Google Cloud y una cuenta de
servicio que no hace falta: verificar solo necesita el id del proyecto. Los tests firman tokens locales con
`tests/firebase_double.py` y nunca salen a internet.

**Verificación sin atajos.** `algorithms=["RS256"]` fijo (nunca el `alg` del encabezado) y
`options={"require": ["exp", "iat", "aud", "iss", "sub", "auth_time"]}`: un claim que falta es `401`, igual que uno
equivocado. Sin `email` o con `email_verified` falso, `403`. Las claves de Google se bajan con timeout corto, se
refrescan como mucho cada 60 s (un `kid` desconocido no puede forzar una bajada por request) y se recuerdan los `kid`
rechazados; si no se pueden bajar y no hay una clave en caché, `503`: nunca se acepta un token sin verificar su firma.

**El doble entra solo por `app.dependency_overrides`.** Las rutas reciben la clave con la dependencia `get_signing_key`,
que por defecto devuelve `google_signing_key`; los tests la reemplazan por la del doble. Nada en `app/` importa
`tests` ni lee una variable de entorno para cambiar de verificador: en producción no hay forma de activar el doble.

**Las rutas de la cuenta van aparte, bajo `/api/v1/account`.** Lo que hace una cuenta es un subconjunto de lo del admin
(solo sus atletas, solo con inscripciones abiertas), con otro tipo de token. En rutas propias cada endpoint tiene un
solo dueño y una sola regla de permisos, y los routers del admin no cambian de forma; las reglas compartidas (encajar
en una categoría, el retiro al editar) se usan desde un servicio, no se copian.

**Todo correo pasa por la bandeja.** Se guarda en la misma transacción que marca el torneo y se envía después: si
Brevo falla o el proceso se cae, el correo sigue en la base y se reintenta; y el admin ve lo mismo con clave o sin ella.

## 2026-12-09 — Reglas de la 0.13.0: cuentas, inscripción pública y correos de cierre

Lo que el backlog no decía al escribir las tablas de casos de la 0.13.0 (`BACKLOG.md`); recomendaciones aceptadas el
mismo día.

- **Correo sin verificar: `403`** hasta verificarlo. Los correos de cierre van a esa dirección: sin verificar,
  cualquiera podría mandar listas a un correo ajeno.
- **Las cuentas no tienen roles del equipo.** El equipo sigue con el login actual (2026-12-04); dar un rol a una cuenta
  sería un bloque aparte si se pide.
- **Vincular un atleta que ya tiene cuenta lo pasa a la nueva** (un alumno que cambia de instructor), sin desvincular
  antes.
- **La cuenta retira también lo que inscribió el organizador**, mientras las inscripciones estén abiertas: el atleta es
  suyo.
- **Cambiar de categoría reinicia el pesaje** (`pending`, sin pesos; `not_required` en Festival): el peso se juzga
  contra la categoría nueva.
- **En el pesaje, editar un atleta que deja de encajar** pide confirmar el retiro, como con inscripciones abiertas, y
  el admin lo vuelve a inscribir. Aceptar el cambio y dejar la inscripción hasta cambiar la categoría se descartó: se
  puede olvidar.
- **La lista de cada cuenta va por dueño del atleta**, la inscriba quien la inscriba.
- **Copia al organizador: un solo correo** con todas las listas a `ORGANIZER_EMAIL` (cuida los 300 por día de Brevo).
- **Los correos retenidos sin clave no salen solos** si después se configura la clave (evita mandar listas viejas
  desde `dev`). El admin los reintenta a mano con `POST /tournaments/{id}/outbox/retry`, que también reactiva los
  `failed`: es barato (cambiar estados) y los manda la vuelta siguiente del vigilante.
- **Sin disparo por request.** El vigilante revisa al arrancar y cada minuto; el servicio dormido arranca con el
  primer request, así que ese arranque cubre lo que hacía el disparo, sin repetir la revisión en cada ruta de torneo.
- **Duplicados también con CI de un solo lado** (un niño cargado antes sin CI); si los dos tienen CI distintos, no
  son parecidos.

## 2026-12-10 — Correos de cierre: vigilante, envío y límite diario

Detalles técnicos del carril de correos de la 0.13.0.

- **El vigilante es una tarea asyncio del `lifespan`** que corre `run_once` en un hilo (`asyncio.to_thread`) al arrancar y
  cada 60 s. `CLOSING_EMAILS_WATCHER=off` lo apaga: lo usan los tests (`tests/conftest.py`), que llaman a `run_once` a
  mano con el fixture `clock`. Una clave de Brevo sin `MAIL_FROM` impide arrancar.
- **Una sola vez** = la marca `closing_emails_queued_at` más el bloqueo de la fila del torneo (`with_for_update`, solo
  efectivo en Postgres) dentro de la misma transacción que guarda los correos; un torneo que falla al armarse hace
  rollback, se registra en el log y no frena a los demás.
- **`send_pending` reclama cada correo con `SELECT ... FOR UPDATE SKIP LOCKED`** (solo efectivo en Postgres) y hace
  commit tras cada envío: dos vueltas a la vez no mandan el mismo correo, y si el proceso se cae a mitad de una vuelta,
  uno que ya salió no vuelve a `pending`. Brevo con `401`/`403` deja el correo `held` con el error, sin gastar
  intentos, y corta la vuelta; cualquier otra excepción al enviar cuenta como intento y va al log (sin la clave).
- **Un solo mailer por proceso**: se crea en el `lifespan` y se pasa a `watch`, para no abrir un cliente HTTP por vuelta.
- **Límite diario de 300** (el plan gratis de Brevo): se cuentan los `sent_at` desde las 00:00 UTC y lo que sobra
  sigue `pending` hasta la vuelta del día siguiente.
- **Los `held` no salen solos** al configurar la clave; el admin los reintenta con `POST /tournaments/{id}/outbox/retry`.
- **Una cuenta desactivada no recibe su correo**, pero sus atletas sí van en la copia del organizador (decidido por el
  usuario). El remitente acepta `correo@dominio` o `Nombre <correo@dominio>`.
## 2026-12-10 — Cuentas de la 0.13.0: claves de Google en caché, cuenta tras verificar el correo y una sola regla de inscribir

Detalles técnicos del carril de cuentas; las reglas de negocio están en «Reglas de la 0.13.0».

**Claves de Google.** Se bajan con `httpx` (timeout de 3 s) y se guardan en el proceso. Un `kid` conocido se resuelve en
memoria; uno desconocido solo dispara una bajada si pasaron 60 s desde la última (ese intervalo hace de caché de
rechazados: un `kid` inventado no puede forzar una bajada por request). Las claves vencen a la hora, para no confiar
para siempre en una que Google retiró. Si la bajada falla y no hay clave en caché para ese `kid`, `503`; el intento
fallido también respeta los 60 s.

**La cuenta se crea solo con el correo verificado.** Un token con el correo sin verificar o sin correo da `403` antes de
tocar la base: la cuenta recibe las listas de cierre por correo, y crearla antes dejaría registrar el correo de otro.
Si dos primeros requests del mismo uid chocan con `firebase_uid` único, el que pierde relee la cuenta (savepoint).

**Una sola regla de inscribir.** `register_athlete` (`app/services/registration_rules.py`) la usan el admin y la cuenta:
bloquea el torneo, relee categoría y atleta, y revisa en este orden estado (`409`), encaje (`422`) y duplicados (`409`).
Una inscripción que encaja y ya existe da `409`; una que no encaja da `422` aunque el atleta ya esté inscrito en otra.

**Los tokens de cada tipo no se mezclan.** `is_firebase_token` mira solo el encabezado (`RS256` con `kid`); lo demás
sigue por el verificador `HS256` de siempre. En `/account` un token del login actual da `403` y en un endpoint del admin
un ID token de Firebase verificado también.

**Aviso de duplicados y `409` por CI: oráculo aceptado.** `similar_athlete_ids` y el `409` de CI repetido le dejan a una
cuenta saber que existe un atleta con ese nombre y fecha, o ese CI. Se acepta porque el CI es el único modo de
vincular un atleta existente y el aviso solo trae ids que no dan acceso (`404`). El tope de 200 atletas por cuenta
(`422`) frena el uso masivo de ese oráculo.

**Orden de bloqueos.** Torneos primero (por id ascendente), después la fila del atleta (`apply_athlete_update` y
`register_athlete`): el `PATCH` de peso y la inscripción a la vez no se cruzan ni se bloquean entre sí.

## 2026-12-10 — Editar un atleta confirmado mueve su inscripción en vez de retirarla

Decisión del usuario sobre el hueco del bloque «El admin corrige hasta iniciar» (0.13.0): con la estructura de categorías
disjunta, un inscrito encaja en una sola categoría, así que «cambiar de categoría» sin tocar al atleta nunca prospera.
Ahora, al confirmar un `PATCH /athletes/{id}` que lo saca de su categoría (`registration_open`, o `weigh_in` para el admin),
la inscripción pasa sola a la categoría del mismo torneo donde ahora encaja, con el pesaje vuelto a `pending` y sin pesos
(`not_required` en Festival); si no encaja en ninguna, se retira. La respuesta lo dice (`moved_registrations`,
`withdrawn_category_ids`). Reemplaza «confirmar el retiro y volver a inscribirlo» de «Reglas de la 0.13.0».

## 2026-12-10 — Esqueleto de la 0.14.0: puntaje de poomsae, mínimos en el grupo de grado y una inscripción por modalidad

Decisiones técnicas del esqueleto; las reglas de negocio que faltaban están en «Reglas de la 0.14.0».

**`PoomsaeScore` aparte, una fila por inscripción.** Cumple la regla de extensibilidad (no reusar `Match` ni
`RoundScore`) y cuelga de `Registration`: la categoría y el atleta ya están ahí. `recorded_by` y `recorded_at` son
de la carga original; las correcciones van a su bitácora, `PoomsaeScoreCorrection` (ver «Reglas de la 0.14.0»).

**Puntaje en `Numeric(6, 4)`, leído como `float`.** La base guarda los 4 decimales exactos; la API usa `float` como el
resto de los números (un `Decimal` de Pydantic viaja como texto en el JSON). La validación exige 0 a 10 y hasta 4
decimales, así que dos puntajes iguales se comparan sin errores de redondeo.

**Los mínimos de medalla son columnas del grupo de grado.** Son «por grupo de grado y editables en `draft`», que es
exactamente lo que ya es la estructura: van en el mismo `PUT`, con su bloqueo y su `validate_only`, sin endpoint nuevo.
El esqueleto ya los guarda y los lee, para no aceptar en el contrato campos que se ignoran en silencio.

**«Una por modalidad» sin restricción en la base.** La regla de «una por torneo» ya vivía solo en `register_athlete`,
protegida por el bloqueo del torneo; pasar a «una por modalidad» es cambiar esa consulta. Una restricción única
necesitaría copiar el torneo y la modalidad en la inscripción.

**Las categorías de poomsae se generan en `category_structure.py`**, junto con las de combate (`sync_categories`), no en
`app/services/poomsae.py`: son la misma estructura y la misma sincronización por clave.

**El valor `poomsae` de `discipline` no es aditivo para el código viejo.** El código ≤ 0.13.x no sabe leer una
categoría con ese valor; el downgrade de `e3f9b1c7a254` borra las de poomsae con sus inscripciones
(`.claude/rules/migraciones.md`).

## 2026-12-10 — Reglas de la 0.14.0: poomsae

Lo que el backlog, `para-abel/poomsae.md` y las decisiones anteriores no decían al escribir las tablas de casos de la
0.14.0 (`BACKLOG.md`), confirmado el mismo día.

**Decisiones del usuario:**
- Corregir un puntaje de poomsae es como corregir un combate: solo el admin, dentro de `correction_window_minutes`
  desde la carga original (no desde la última corrección), con bitácora (quién, cuándo y el puntaje anterior). La
  mesa carga una vez; un segundo `PUT` da `409`. Corregir a `null` borra el puntaje (lo cargado al competidor
  equivocado) y la bitácora queda: cuelga de la inscripción.
- `finish` da `409` si alguna categoría de poomsae con competidores no tiene el puntaje de todos, como con combates por
  jugar.

**Recomendaciones aceptadas:**
- Las categorías de poomsae se generan siempre (grupo × edad × género, sin Festival), con el filtro `discipline` en
  `GET /categories` y en la asignación de áreas.
- Los mínimos de medalla nacen nulos y nulo = sin mínimo; el puntaje va de 0 a 10.
- Medallas y lugares salen de los puntajes cargados en el momento (provisionales mientras se carga). «Único» es único
  inscrito, como en combate.
- El descalificado por peso en combate sigue en poomsae (no se pesa).
- `/live`, el stream y «Mis combates» no muestran poomsae: la clasificación pública alcanza.

## 2026-12-16 — Medallas, ranking y premiación de poomsae

**Un solo cálculo.** `category_medals` (`results.py`) devuelve las de poomsae con la misma forma que las de combate, a partir de `poomsae_medals` (`poomsae.py`); podios, ranking y premiación parten de ahí. `without_fight` es siempre `false` en poomsae y el oro de poomsae cuenta como `gold` en el ranking (el mínimo del único inscrito ya exige mérito).

**El lugar de premiación sigue a la medalla.** Si el competidor lleva medalla, su lugar es el de la medalla (1 a 3 coinciden siempre con el podio, como en combate); si no, el de `poomsae-ranking`. Con un único inscrito que solo alcanza la plata, la medalla es plata y el lugar 2, aunque la clasificación lo ponga 1.º; sin medalla es 1.

**Mínimos solo con un inscrito.** «Único» es una sola inscripción en la categoría, con o sin puntaje; con dos o más no hay mínimos y un único puntaje cargado es oro por orden. Un mínimo nulo no exige nada: con oro nulo, el único inscrito con puntaje es oro aunque el de plata sea mayor.

**El acta de poomsae da `422`** hasta que haya un formato propio: el acta describe combates.

## 2026-12-16 — Ausente en poomsae y decisiones de la revisión

Decisiones del usuario sobre las críticas de `docs/REVISION.md`.

**Ausente en poomsae (#10).** Sin una marca de ausencia, el primer competidor que no se presenta deja el torneo imposible de finalizar. La mesa de control (o el admin) marca a un competidor de poomsae como `no_show` (no se presentó) o `withdrawn` (se retiró) con `PUT /registrations/{id}/poomsae-absence`, y `finish` exige a cada uno puntaje **o** marca. La marca es una columna nula de la inscripción (`poomsae_absence`): aditiva, sin tabla ni estados nuevos del pesaje, que es de combate. Es excluyente con el puntaje: con puntaje cargado se rechaza (primero el admin lo corrige a nulo) y a un ausente no se le carga puntaje; quitar la marca (`DELETE`, `409` si no hay) lo devuelve a competir. El ausente queda al final de la clasificación, sin lugar ni medalla ni entrega de premio, pero sigue contando como inscrito para el «único inscrito» de los mínimos (coherente con «único» = único inscrito).

**Un solo bronce (#4).** Se mantiene uno en combate y en poomsae; no hay `bronze_count`.

**Desempate (#11).** Se deja como está: el puntaje del desempate reemplaza al original y repetir un puntaje de la categoría da `422`. Un campo `tiebreak_score` aparte queda fuera hasta que Abel lo pida.

**Mínimos (#12).** Se dejan como están: solo se aplican al único inscrito y nulo = sin mínimo.

## 2026-12-16 — Código sin comentarios ni docstrings

**Decisión del usuario:** «Quiero borrar todos los comentarios, la IA tiene que leer código en vez de comentarios».
`app/`, `tests/`, `alembic/` y `scripts/` quedan sin comentarios ni docstrings. Lo que decían pasó a nombres,
constantes, funciones con nombre y nombres de test (`..._caso_N` para las tablas del BACKLOG). Lo que no cabe en código
está abajo.

**Excepciones:** las directivas (`# noqa`), y `__doc__ = "..."` como primera línea de los enums y modelos que describen
`/docs`. Pydantic v2 toma de ahí la descripción del OpenAPI; `json_schema_extra` no sirve para enums y lo heredarían las
subclases. Los `\n` del texto son contrato.

**Efecto:** Alembic toma el mensaje de cada revisión de la docstring del módulo, así que `alembic history` y el log de
`upgrade` muestran solo los ids; el mensaje queda en el nombre del archivo. `script.py.mako` ya no genera docstrings.

**Porqués que estaban en comentarios.**

Bloqueos y concurrencia:
- Siempre se bloquea primero el torneo y después la fila (`lock_and_reread_or_404`, `lock_tournament_or_404`); en otro
  orden dos requests se esperan uno al otro. Varios torneos: por id ascendente, después el atleta (cambio de peso de un
  atleta). Cambiar la categoría de una inscripción: torneo, inscripción (un pesaje a la vez espera) y atleta. La fila se
  relee tras el bloqueo porque otro request pudo borrarla o cambiarla mientras se esperaba.
- `lock_tournament_or_404` vive en `app/services/tournament_access.py` para que los servicios no importen de
  `app.api`; bloquea hasta el commit (Postgres; SQLite lo ignora).
- El `IntegrityError` de `account_for_identity` y de `create_team_user` es otro request que creó la misma cuenta o el
  mismo `username` a la vez.
- Correos: todo correo pasa por la bandeja en la misma transacción que lo genera; `send_pending` reclama con
  `FOR UPDATE SKIP LOCKED` (por eso `test_concurrent_outbox.py` solo corre en Postgres) y hace commit tras cada envío.
  `DAILY_LIMIT = 300` es el plan gratuito de Brevo. El vigilante de cierre corre dentro del proceso (al arrancar y cada
  minuto) y el bloqueo del torneo evita correos dobles.
- `/live`: sesiones cortas propias (`get_session_factory`, `_user_of`) porque con `get_db` la conexión quedaría tomada
  mientras dura el SSE. SSE escrito a mano, un solo sondeo de versión y una sola foto por torneo y versión (2026-12-04).
  Vale porque la API corre en un solo proceso; con varios, el contador tendría que salir de la base (`LISTEN/NOTIFY`).
  `get_snapshot` es bloqueante: desde async, en un hilo. El ping existe porque los proxies cortan conexiones sin
  tráfico.

Modelos y esquemas:
- Tipo y nulidad salen de `Mapped[...]`; `mapped_column` lleva solo lo que no se deduce, y el DDL tiene que seguir
  igual a las migraciones.
- Fechas y horas de la base: UTC sin zona; `schemas.StoredUtc` las devuelve con zona.
- `Bracket.tournament_id` es `nullable=True` solo porque las migraciones 0.x únicamente agregan columnas opcionales; el
  código siempre la llena. `Tournament.brackets` va sin `delete-orphan` porque una llave también cuelga de su categoría.
- `PoomsaeScoreCorrection` cuelga de la inscripción y no del puntaje porque corregir a `null` borra el puntaje.
- `correction_window_minutes` es el plazo de los reclamos (Abel). `EMAIL_LENGTH = 254`: RFC 5321.
- `schemas.py` usa `import datetime` porque un campo `date: date` se pisa a sí mismo. `Int4`: SQLite no hace cumplir el
  int4 de Postgres y un número mayor era un 500. `WeightKg` solo en entrada: los `*Read` validan lo ya guardado, que
  puede ser anterior a la regla del decimal.

Reglas de negocio:
- La edad se cuenta por año de nacimiento (Art. 4 del reglamento WT); por eso cambiar el año del torneo con inscritos
  se rechaza.
- Un atleta ajeno responde 404 y no 403, para no revelar que existe. Solo el admin vincula un atleta a una cuenta.
- En público no se ve que alguien no entró en el primer pesaje mientras puede entrar en el segundo: hay menores.
- La hora de inicio de los combates se puede fijar hasta iniciar, para ver horas estimadas desde el sorteo. El combate
  en curso cuenta una duración entera: no hay hora real de inicio.
- `round_number` tiene que ser el siguiente para que un reenvío (respuesta perdida por mala señal) se rechace.
- «El combate siguiente ya se peleó» = tiene rounds o no está `pending` (2026-12-04).
- Sorteo: `seeding_order` es la construcción clásica (cada seed con `size + 1 - seed`), así dos byes nunca caen juntos;
  `_pair_avoiding_same_club` agrupa por club y solo el club más grande, si pasa de m/2, choca `c - m/2` veces, el mínimo
  posible.
- La estructura Copa Diamante 2026 sale de la convocatoria real del club (plantilla en Notion); `DEFAULT_AREAS` son dos
  porque el club suele armar dos (Abel) y la migración `b2d7f4a91c38` repite los valores.
- Roles e `is_active` se leen de la base en cada request; el admin del `.env` es superadmin sin fila en `team_users`.
  Reemplazar la fila de un rol que se queda chocaría con la clave `(user_id, role)`.
- Un ID token de Firebase nunca da acceso al admin ni al equipo. PyJWT contra el JWKS público de Google, sin
  `firebase-admin`; `JWKS_MIN_REFETCH_SECONDS` evita que un `kid` inventado fuerce una bajada por request y
  `JWKS_MAX_AGE_SECONDS`, que una clave retirada valga para siempre. `CLOCK_SKEW_SECONDS` repite el de `app/auth.py`
  porque `auth.py` importa ese módulo.
- `staging` admite `CORS_ORIGINS=*` para probar un frontend externo; `production` no. Los tags de `/docs` son contrato:
  los generadores de clientes los usan para nombrar clases.
- `poomsae.py` es un esqueleto: su especificación está en las tablas de la 0.14.0; `poomsae_medals` espera las
  categorías con `registrations`, su `poomsae_score` y `grade_group` ya cargados.

Tests:
- `FrozenClock`: la hora de los tests no sigue la real porque el reloj de WSL a veces retrocede y un torneo recién
  pasado a Pesaje volvía a parecer abierto.
- `tests/permissions.py` es la tabla «Permisos por endpoint» (0.12.0) y no importa `app` porque la usa el simulador.
  Las reglas del caos tampoco se importan de `app`: un error de la regla se repetiría en la prueba.
- Los límites de peso de la Copa Diamante se escriben a mano en los tests para detectar un error de tipeo en la
  constante.
- Archivos que mezclan dos tablas con números repetidos llevan prefijo: `test_areas_`/`test_asignacion_`,
  `fases_casos_N`/`hora_estimada_caso_N`, `test_minimos_caso_N`. Los casos de medallas de `test_podium_rules.py` y
  `test_api_podiums.py` son los de 2026-11-30 y `docs/API.md`.
- Casos cubiertos en otro lado: simultaneidad de la inscripción pública en `tests/chaos/test_concurrent_accounts.py`;
  403 de correcciones en los tests de permisos; hora estimada 1-3 en `test_api_tournament_schedule.py`; casos 9-10 de
  `/live` sobre `live_board` y el 11 en `scripts/load_test_live.py`.
- Simulador: `ELIGIBLE_CHECK_RATE` y `FINISHED_RESEND_RATE` son muestras porque cada chequeo cuesta un request;
  `DEFAULT_SEEDS = 1` porque un torneo simulado son ~300 requests. El código de cada invariante va en el mensaje del
  assert.
- El organizador caótico tiene un camino feliz (`advance_lifecycle`, `weigh_everyone`,
  `finish_ready_matches_with_red_winning`) para que Hypothesis llegue al pesaje, los combates y `finish`.

Migraciones y scripts:
- `ALTER TYPE ... ADD VALUE` va en `autocommit_block` porque Postgres no lo permite en una transacción; los downgrades no
  quitan valores de enum porque Postgres no puede borrarlos.
- `b7e2d9c41f05`: el grado al azar de los atletas existentes se acordó con el usuario. `e5c7a3f90b18` borra columnas
  viejas porque las bases se vaciaron el 2026-11-26. `d8e3a5f1c724` marca los torneos ya cerrados para que el vigilante
  no mande correos viejos.
- `seed_demo_api.py`: la categoría de cada `CategorySpec` es la de la estructura donde encajan sus atletas; las edades
  salen del año de la fecha provisoria y pueden quedar corridas un año (aceptado: es la demo).
- `load_test_live.py`: clientes y servidor comparten máquina, así que la latencia es una cota pesimista; el objetivo
  p95 < 1 s con 300 clientes viene de la 0.11.0.

## 2026-12-18 — Los 422 de formato dicen en español qué está mal

`detail` está pensado para mostrarlo tal cual, pero el `msg` de los `422` de formato llegaba en inglés de Pydantic
(«Field required», «String should have at most 60 characters») y los validadores propios con el prefijo «Value error,».
`app/errors.py` reescribe solo `msg`, según `type` y los límites de `ctx`, y deja igual `loc`, `type`, `input` y `ctx`:
el frontend que decide por `type` o `loc` no cambia. Un `type` sin texto en español conserva el mensaje de Pydantic, así
que un tipo nuevo nunca deja un `msg` vacío. No se agrega el nombre del campo al mensaje: lo da `loc`, y el frontend lo
muestra junto a su input. Con un mínimo de 1, «No puede quedar vacío» y «al menos un elemento» en vez del número.

## 2026-12-18 — Ruta inexistente y método no aceptado, en español

Los `404` y `405` que arma el enrutador de FastAPI (no los de la app) llegaban como «Not Found» y «Method Not Allowed».
`routing_errors_in_spanish` (`app/errors.py`) cambia el texto solo cuando sigue siendo la frase inglesa por defecto del
código, así que un `HTTPException` de la app con su propio `detail` («Club no encontrado») pasa igual. El `405` nombra
el método pedido y los que la ruta acepta (los mismos de la cabecera `Allow`), porque el error típico del frontend es
el método equivocado sobre una ruta bien escrita. El resto del manejo lo sigue haciendo el de FastAPI (cabeceras,
códigos sin cuerpo).

## 2026-12-18 — Reenviar el mismo puntaje de poomsae es un 200

La mesa de control carga desde el celular con mala señal: si la respuesta del `PUT .../poomsae-score` se pierde, reenvía.
Antes el reenvío daba `409` «ya tiene puntaje: lo corrige el admin» y la mesa llamaba al admin por un puntaje que ya
estaba bien (REVISION #14). Ahora el mismo puntaje (comparado a 4 decimales, como el empate) responde `200` con lo ya
cargado: es lo que promete un `PUT`. No toca `recorded_by` ni `recorded_at`, para que un reenvío no reinicie el plazo de
corrección ni cambie quién lo cargó. Un puntaje distinto sigue siendo `409` (cambiarlo es una corrección del admin, con
bitácora), y con el torneo fuera de `in_progress` el reenvío también es `409`: el estado del torneo se revisa primero.

## 2026-12-18 — Quitar la marca de ausente dos veces es un 204

Mismo caso que el reenvío del puntaje: si la respuesta del `DELETE /registrations/{id}/poomsae-absence` se pierde por
mala señal, la mesa reintenta, y antes el reintento daba `409` «El competidor no está marcado ausente» aunque el
competidor ya estaba como la mesa quería. Un `DELETE` promete el estado final, no el cambio: sin marca responde `204` y
no toca nada (tampoco un puntaje cargado). Lo mismo cuando dos mesas quitan la marca a la vez. El estado del torneo se
revisa primero, así que fuera de `in_progress` sigue el `409`; una inscripción de combate, `422`.

## 2026-12-18 — `in_combat` en cada combate

«En combate» es `status` `pending` con algún round, y el frontend tenía que deducirlo (fácil de leer mal: un combate
peleándose dice `pending`, como uno que ni empezó). Se suma `in_combat` a `MatchRead` en vez de un `status` nuevo: es
aditivo, no cambia `status` ni `phase` para quien ya los usa, y no se guarda (lo calcula `Match.in_combat`, la misma
regla que usan la foto en vivo para elegir el combate actual y el `DELETE` de un área). La revisión lo proponía
(«Riesgos de código»).

## 2026-12-18 — Con Brevo caído, la vuelta de correos se corta en el primero

Antes cualquier fallo al enviar sumaba un intento y la vuelta seguía con el próximo correo. Si Brevo no respondía
(sin red, `429` o `5xx`), cada vuelta del vigilante gastaba un intento de **todos** los `pending` (y esperaba 10 s por
cada uno, así que una bandeja de 300 tardaba casi una hora por vuelta): con 5 minutos de caída toda la bandeja quedaba
`failed` y el admin tenía que reintentarla a mano. Ahora `BrevoMailer` levanta `MailerUnavailableError` en esos casos
y `send_pending` corta la vuelta ahí: solo el primer correo suma el intento, como sonda. Se sigue contando el intento
de la sonda para que un correo que siempre provoca un `5xx` no frene la bandeja para siempre: a los 5 intentos queda
`failed` y el siguiente pasa a ser la sonda. Un `4xx` que no es de la clave (dirección inválida) es del correo, no de
Brevo, y sigue sin frenar a los demás.
