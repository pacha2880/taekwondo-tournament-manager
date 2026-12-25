# Postura P: Python para el lenguaje, Supabase para la base

## Tesis del lenguaje

Si hay que mudarse, conviene mudar una cosa por vez. Con Python la mudanza toca **4 de los 73 archivos de `app/`** [M] y ninguna regla del torneo. Con otro lenguaje cambian además 7.550 líneas.

**No pude correrlo en Workers:** esta máquina no baja Pyodide. Todo lo medido es nativo; `worker.py` no se ejecutó.

## Tesis de la base

- **Con el backend en Cloudflare:** Supabase Pro da precio fijo, copia diaria de 7 días y avisos en vivo sin Durable Object. Neon también sirve por Hyperdrive: la ventaja es chica.
- **Con el backend en Render:** aquí es más fuerte. `watch` consulta cada minuto y agota Neon gratis hacia el día 17. Supabase gratis no cobra por hora y esas consultas cuentan como actividad contra la [pausa](https://supabase.com/docs/guides/platform/free-project-pausing), aunque sin garantía [L]. **Pero gratis no tiene [copias](https://supabase.com/docs/guides/platform/backups)** [L], y hay datos de menores.

| Producción y dev, al mes, solo base [L] | USD |
|---|---|
| Neon gratis, si `watch` deja de consultar cada minuto | 0 |
| Neon Launch siempre despierto | unos 19 |
| Supabase gratis, dos proyectos, sin copias | 0 |
| Supabase Pro y dev gratis en [otra organización](https://supabase.com/kb/troubleshooting/keeping-free-projects-after-pro-upgrade-Kf9Xm2) | 25 |
| Los dos en [Pro](https://supabase.com/docs/guides/platform/billing-faq) | 35 |

## Lo medido [M]

**Python**, con 3.14 y las versiones de Pyodide (SQLAlchemy 2.0.48, psycopg 3.3.5, pydantic-core 2.41.5, FastAPI 0.136.1), sin uvloop, httptools ni greenlet:

- Sin tocar el código, pasan las 475 pruebas de siempre.
- Adaptado, pasan las mismas 475, y 66 de 66 de carreras, en vivo, correos y Firebase contra Postgres por un pooler en modo transacción, que imita a Hyperdrive.
- Cambian `database.py` (una conexión por pedido), `live_board.py` y `live_stream.py` (la versión sale de Postgres) y `firebase_auth.py` (un candado retenido durante la red). Son 78 líneas nuevas y 100 quitadas, más `worker.py`, unas 40.

| Base a 2,4 ms, p50 y CPU | Hoy | Forma Worker |
|---|---|---|
| Categorías con inscritos | 32 ms, 12 ms | 28 ms, 9 ms |
| Llave más grande | 75 ms, 15 ms | 75 ms, 13 ms |
| `/live` sin cambios | 1,7 ms, 0,8 ms | 11 ms, 2 ms |

- Sin pooler al lado, cada pedido suma unos 7 ms.
- **Memoria nativa:** 109 MB al importar y pico de **173 MB** con una contraseña del equipo, porque argon2 pide 64. El [tope](https://developers.cloudflare.com/workers/platform/limits/) es 128 [L]. En WebAssembly podría bajar [S].

**Supabase**, imitado con pgbouncer 1.22, que no es su pooler:

- Modo sesión, sin tocar el código: pasan las 18 migraciones y 58 de 58 pruebas de carreras, en vivo y correos, con la misma latencia.
- Modo transacción con psycopg de fábrica: fallan 62 y 65 de 480. Con `prepare_threshold=None`, ninguna.
- Los 12 pedidos a la vez entran en 15 conexiones. Dos procesos, como en un deploy, esperaron 1,5 s en lugar de 0,5, sin errores. El pooler real puede [rechazar](https://supabase.com/docs/guides/database/prisma/prisma-troubleshooting) [L].
- `pg_dump` 0,4 s y `pg_restore` 0,7 s, 110 KB, mismo hash de todas las filas.

## Qué cambia en el código con Supabase

- **Render:** solo `DATABASE_URL`, en modo sesión (puerto 5432), porque la conexión directa es [IPv6](https://supabase.com/docs/guides/database/connecting-to-postgres) [L].
- **Workers:** Hyperdrive con conexión directa y sin caché; Alembic, desde el CI.
- **No usar su login:** ya está Firebase, y pide poner un [`role`](https://supabase.com/docs/guides/auth/third-party/firebase-auth) a cada usuario.
- **No usar su API automática ni permisos por fila:** duplicarían en SQL reglas que viven en Python, y expondrían tablas con CI y peso. [Apagarla](https://supabase.com/docs/guides/api/securing-your-api.md) antes de cargar un solo dato.
- **Tiempo real, solo en Workers:** un aviso «cambió» por [`realtime.send`](https://supabase.com/docs/guides/realtime/broadcast), sin datos adentro. Quien mira vuelve a pedir la foto: en un canal público cualquiera puede emitir.

## Plan

1. Una llave en Python Workers, con copia de la base. Medir CPU, memoria y arranque.
2. Backend primero, con la base quieta. El correo pasa a cron, cada hora: cada minuto también desvelaría a Neon.
3. La base, otra semana: Ohio, API apagada, ensayo. Corte: parar escrituras, volcar, restaurar, comparar hashes, cambiar la URL. Unos 15 minutos [S].
4. Vuelta atrás: antes de la primera escritura, la URL vieja. Después, el mismo volcado al revés. Neon queda dos semanas.

## Riesgos y lo que no resuelve

- Python Workers tiene tres meses; psycopg, ningún ejemplo oficial [L].
- Un candado retenido durante la red puede colgar el isolate [S]. Encontré dos [C].
- No arregla las consultas por fila: inscripciones sigue en 1 s con 180 ms de CPU.
- `/live/stream` consulta la base cada segundo por pantalla: no sirve para 500.

## Qué me haría abandonar

- **Python:** memoria real sobre 110 MB, CPU más de tres veces la nativa, o que psycopg no funcione por Hyperdrive.
- **Supabase:** que arreglar `watch` baste y los siete días de Neon Launch cubran las copias. **En Cloudflare creo que es así: no movería la base.** En Render la elegiría pagando Pro, o con un volcado diario cifrado.
