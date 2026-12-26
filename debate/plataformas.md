# Qué exige cada plataforma

Leído el 25 de diciembre de 2026 en la documentación oficial. **[L]** leído · **[M]** medido aquí · **[S]** supuesto.

## Precios

| | Fijo al mes | Qué da |
|---|---|---|
| Render Free | 0 | 0,1 CPU, 512 MB, duerme a los 15 min ([free](https://render.com/docs/free)) |
| Render Starter (hoy también `0.5c-512mb`) | 7 USD | 0,5 CPU, 512 MB, no duerme ([planes](https://render.com/docs/compute-plans), [precios](https://render.com/pricing)) |
| Render, 1 CPU y 2 GB | 25 USD | |
| Workers Free | 0 | 100.000 pedidos al día, **10 ms de CPU por pedido** ([límites](https://developers.cloudflare.com/workers/platform/limits/)) |
| Workers Paid | 5 USD por cuenta | 10 M de pedidos y 30 M de ms de CPU al mes; después 0,30 USD por millón y 0,02 USD por millón de ms ([precios](https://developers.cloudflare.com/workers/platform/pricing/)) |
| Neon Free / Launch | 0 / por uso | 100 CU-hora; Launch 0,106 USD por CU-hora sin mínimo ([precios](https://neon.com/pricing)) |

Hyperdrive viene incluido: 100.000 consultas al día en Free, sin tope en Paid. **[S]** Pacha ya usa Workers en otro proyecto; no se sabe si con el plan pago.

## Workers en general

- **[L]** 128 MB por isolate, arranque de 1 s como máximo, 6 conexiones salientes a la vez por invocación, sin límite de duración HTTP
  ([límites](https://developers.cloudflare.com/workers/platform/limits/)).
- **[L]** Se puede fijar el Worker cerca de la base: `placement.region = "aws:us-east-2"`. Vale solo para `fetch()`; lo programado (cron) corre donde sea, y hay que pasarlo por un
  Service Binding si toca la base ([placement](https://developers.cloudflare.com/workers/configuration/placement/), actualizado el 17/12/2026).
- **[L]** No hay memoria compartida entre isolates: la versión y la caché de `/live` tendrían que ir a un Durable Object (Paid: 1 M de pedidos y 400.000 GB-s incluidos) o a la base.
- **[L]** Hyperdrive agrupa en modo transacción: `BEGIN … COMMIT` y los `pg_advisory_xact_lock` funcionan; los bloqueos de sesión, no. **Guarda en caché las lecturas 60 s por defecto y no las invalida al
  escribir**: para esta app hay que crear la configuración con `--caching-disabled`. Su documentación no nombra `SELECT … FOR UPDATE` ni `LISTEN/NOTIFY`
  ([Hyperdrive](https://developers.cloudflare.com/hyperdrive/llms-full.txt), [límites](https://developers.cloudflare.com/hyperdrive/platform/limits/)).
- **[S]** `FOR UPDATE` dentro de una transacción debería funcionar, porque la conexión se retiene hasta el `COMMIT`. No se probó.
- El navegador no llama a la API (ver `hechos.md`), así que estar en el borde cerca de Bolivia no acerca nada: el cliente es Vercel.

## Python en Workers

- **[L]** Disponible para todos desde el **21/09/2026** ([anuncio](https://blog.cloudflare.com/python-workers-ga/)) y con Hyperdrive desde el **16/09/2026**
  ([cambio](https://developers.cloudflare.com/changelog/post/2026-09-16-hyperdrive-python-workers/)). Tiene tres meses.
- **[L]** Corre CPython compilado a WebAssembly (Pyodide). FastAPI está soportado; con `fastapi`, `httpx` y `pydantic` el arranque en frío medio publicado es de **1,03 s**
  ([dic. 2025](https://blog.cloudflare.com/python-workers-advancements/)).
- **[L]** Controladores de Postgres probados por ellos: `asyncpg` (recomendado), `pg8000` y `psycopg`. SQLAlchemy solo en modo síncrono, porque no hay `greenlet`
  ([ejemplo](https://developers.cloudflare.com/hyperdrive/examples/python-workers/)).
- **[L]** El paquete oficial `workers-runtime-sdk` 1.9.7 reemplaza `anyio.to_thread.run_sync` por una llamada directa: los endpoints `def` funcionan, uno por vez dentro del isolate salvo mientras esperan la red.
- **[L]** Paquetes de `requirements.txt` en [Pyodide 314](https://pyodide.org/en/stable/usage/packages-in-pyodide.html): están SQLAlchemy 2.0.48, psycopg 3.3.5, cryptography 47, argon2, pydantic-core 2.41.5, orjson; no están
  `uvloop`, `httptools`, `watchfiles` ni `greenlet`. Son otras versiones que las fijadas hoy, y Python 3.14 en vez de 3.10.
- **`workerd` con Python no se pudo correr aquí:** la red de esta máquina bloquea su descarga (`pyodide-capnp-bin.edgeworker.net`, `index.pyodide.org`). En el cuarto debate este `app/` sí corrió en Pyodide desde npm, en Node
  (`hechos.md`, sección 15). **Nada de Python se midió en Cloudflare.**
- **[S]** La CPU por pedido sería mayor que en Render: WebAssembly suele ser más lento que nativo. Con 10 ms de tope, el plan Free no alcanza ni para la lista de categorías de hoy (11 a 13 ms nativos).

## Rust en Workers

- **[L]** `tokio-postgres` con el `Socket` de `workers-rs` y Hyperdrive está soportado ([crates](https://developers.cloudflare.com/workers/runtime-apis/webassembly/rust/crates/)). `sqlx` y `tokio` con red solo en una
  [vista previa experimental](https://github.com/cloudflare/workers-rs/tree/main/examples/emscripten-sqlx) que exige un `tokio` parcheado.
- **[M]** `sqlx` normal no compila para Workers (`mio` rechaza `wasm32-unknown-unknown`). O sea: **el código de base de datos de un Rust para Render no pasa tal cual a Workers**; el resto, sí.
- **[M]** `prototipos/rust_workers` lista las categorías con inscritos con el mismo JSON que hoy: 833 KB de wasm (306 KB comprimido), p50 8,5 ms en `wrangler dev` local con Hyperdrive simulado, abriendo la conexión en cada pedido.
  `workerd` gastó 6,5 ms por pedido, que incluyen el proxy y las trazas de desarrollo: no es la CPU que cobraría Cloudflare.

## El contenedor de hoy en Cloudflare

- **[L]** Cloudflare Containers corre una imagen Docker cualquiera, en el plan pago: [resumen](https://developers.cloudflare.com/containers/). Tipos: `basic` 1/4 vCPU y 1 GiB, `standard-1` 1/2 vCPU y 4 GiB.
  Se cobra 0,009 USD por GiB-hora y 0,072 por vCPU-hora usada, con 25 GiB-hora y 6,25 vCPU-hora incluidos ([precios](https://developers.cloudflare.com/containers/pricing/)).
- **[L]** Arranque en frío «a menudo de 1 a 3 s» más lo que tarde la app; **la región no se elige directamente** y puede cambiar entre arranques ([preguntas](https://developers.cloudflare.com/containers/faq/)).
- Cuenta: un `basic` encendido todo el mes son 730 GiB-hora, unos 6,3 USD de memoria más los 5 del plan, sin contar CPU ni disco. No es más barato que Render Starter.

## Bases de datos

Leído el 25 de diciembre de 2026, sumado a pedido de Pacha para el cuarto debate (`si-cloudflare/`).

| | Neon Free | Neon Launch | Supabase Free | Supabase Pro | Cloudflare D1 | Durable Object con SQLite |
|---|---|---|---|---|---|---|
| Al mes | 0 | por uso, 0,106 USD por CU-hora, sin mínimo | 0 | **25 USD** el primer proyecto, 10 más cada otro | gratis con topes diarios, o en el plan de 5 USD de Workers | igual: 100.000 pedidos al día gratis |
| Duerme | a los 5 min, despierta en cientos de ms | igual, se puede apagar | se **pausa** tras una semana con poca actividad | no | no aplica | no aplica |
| Tope de cómputo | 100 CU-hora al mes por proyecto; al pasarse se suspende | no | CPU compartida, 0,5 GB, sin tope de horas | CPU compartida, 1 GB | un hilo por base | un hilo por objeto |
| Tamaño | 1 GB | por uso | 500 MB | 8 GB | 10 GB (500 MB gratis) | 10 GB |
| Vuelta atrás | 6 horas | hasta 7 días | **ninguna** | copia diaria, 7 días; a un punto exacto, unos 100 USD más | a cualquier punto de 30 días (7 gratis) | a cualquier punto de 30 días |
| Proyectos o ramas | 100 proyectos y 10 ramas | igual | 2 proyectos activos | se cobran | muchas bases | uno por torneo |
| Es Postgres | sí | sí | sí | sí | no, SQLite | no, SQLite |

Fuentes [L]: [Neon](https://neon.com/pricing); Supabase: [precios](https://supabase.com/pricing), [cómputo](https://supabase.com/docs/guides/platform/compute-and-disk), [pausa](https://supabase.com/kb/faqs/platform/free-project-pausing),
[copias](https://supabase.com/docs/guides/platform/backups), [regiones](https://supabase.com/docs/guides/platform/regions) (está Ohio, como hoy); D1: [límites](https://developers.cloudflare.com/d1/platform/limits/),
[precios](https://developers.cloudflare.com/d1/platform/pricing/); [Durable Objects](https://developers.cloudflare.com/durable-objects/platform/pricing/).

- **[L] Supabase y Render.** La conexión directa de Supabase es solo IPv6, y Supabase lista a Render entre los servicios que [solo hablan IPv4](https://supabase.com/kb/troubleshooting/supabase--your-network-ipv4-and-ipv6-compatibility-cHe3BP).
  Quedan el [pooler en modo sesión](https://supabase.com/docs/guides/database/connecting-to-postgres), que admite sentencias preparadas y es gratis, o el agregado de IPv4 (unos 4 USD, solo en Pro).
- **[L] Supabase y Workers.** Hyperdrive funciona con su [conexión directa](https://developers.cloudflare.com/hyperdrive/examples/connect-to-postgres/postgres-database-providers/supabase/), con `pg` o Postgres.js y no con el cliente de Supabase.
- **[L] Lo que Supabase suma sobre Postgres:** login propio (y acepta [Firebase](https://supabase.com/docs/guides/auth/third-party/firebase-auth), con un campo `role` en cada usuario), archivos, API automática con permisos por fila, y
  tiempo real: 200 conexiones y 2 millones de mensajes gratis; 500 y 5 millones en Pro ([precios](https://supabase.com/docs/guides/realtime/pricing)).
- **[L] D1 no tiene transacciones interactivas:** `BEGIN` y `COMMIT` se rechazan; hay [`batch()`](https://developers.cloudflare.com/d1/worker-api/d1-database/), una lista de sentencias que entra entera o no entra. No se puede leer, decidir en el código y escribir bajo el mismo bloqueo.
- **[C] Lo que el código usa hoy de Postgres:** `SELECT … FOR UPDATE` en torneo, combate, inscripción, atleta y cuenta; `SKIP LOCKED` en la bandeja de correos; una docena de tipos `ENUM`; 18 migraciones de Alembic. No usa `LISTEN/NOTIFY`,
  `JSONB` ni bloqueos consultivos. El login del público es de Firebase y el del equipo es propio (`app/services/firebase_auth.py`, `team.py`). `docs/DECISIONS.md` pide conexión directa porque el pooler por transacción rompe
  las migraciones y las sentencias preparadas de psycopg 3.
