# Postura T: TypeScript, y seguir en Neon

## Lenguaje: TypeScript

No gana por velocidad: Rust empata. Gana porque frontend y backend quedarían en un solo lenguaje, sin WebAssembly de por medio, y la rebanada difícil jugó igual que Python.

**Lo medido [M].** `POST /matches/{id}/rounds` entero y la lista de categorías, con `pg`, en `wrangler dev`. Guardar, leer y los celulares pasaron por un agrupador por transacción mío que imita a Hyperdrive.

| | Python (`dev`) | TypeScript | Rust |
|---|---|---|---|
| Jugar, 263 y 301 pedidos | referencia | 0 distintos, tablas iguales | 0 en 263 (`hechos.md`) |
| Formato y permisos, 309 pedidos | referencia | 50 distintos | 36 |
| Guardar, base a 2,4 ms, p50 (2 corridas) | 75 y 66 ms | 27 y 31 ms | 26 y 23 ms, nativo |
| Leer categorías, p50 (2) | 32 y 31 ms | 11 y 11 ms | 12 y 11 ms, Worker |
| CPU de `workerd` por esa lectura | – | 5,9 y 6,4 ms | 6,3 y 6,4 ms |
| Paquete comprimido | – | 200 KB, las dos rutas | 307 KB, solo la lectura |

- La ventaja sobre Python son menos viajes, no el lenguaje: Python con menos dio 22 ms (`hechos.md`, 14).
- De los 50 distintos, 49 dan `422` en los dos y cambia el texto: JSON roto, `NaN` y números extremos. En el otro, un cuerpo binario, Python da `500`.
- Dos celulares sobre el mismo round: 60 de 60 veces un `201` y un `409`. Dos en TypeScript y dos en Python sobre la misma base: 46 de 46 con un solo `201`. **Se puede convivir y migrar por rutas.**
- Son 315 líneas con reglas y lectura; Rust, 320 sin las reglas. Anduvo en minutos porque reusé las consultas de Rust y las 53 líneas de reglas.

**Contrato [M].** El OpenAPI se genera con `@hono/zod-openapi`. Para esta ruta, los tipos de entrada y salida que usa Kike son idénticos a los de hoy. Faltan sus errores y las otras 90 operaciones.

**El olvido de un caso [M].** Agregué un estado de combate y el compilador marcó los tres lugares que lo olvidaban. Dos huecos:

- No ve una columna mal escrita en SQL a mano. Con `kysely`, que lee los tipos de la base, sí.
- Dejó pasar dos `await` olvidados en la transacción. Uno lo ve `no-floating-promises`; el otro, solo si se anota el tipo de la respuesta.

**Las personas.** Kike ya escribe TypeScript [C] y podría arreglar el backend. A Pacha, que viene de C++, Rust le sería más familiar [S]: aquí TypeScript pierde.

## Base: Neon con Hyperdrive

El código depende de `SELECT … FOR UPDATE`, `SKIP LOCKED` y `ENUM` [C]. Con Neon todo sigue, y Render y Workers comparten la base durante el cambio.

- `FOR UPDATE` funcionó con agrupación por transacción [M, en mi agrupador]. Hyperdrive documenta [ese modo y las sentencias preparadas de `pg`](https://developers.cloudflare.com/hyperdrive/concepts/connection-pooling/) y no nombra bloqueos de fila [L].
- Pide la [conexión directa de Neon](https://developers.cloudflare.com/hyperdrive/examples/connect-to-postgres/postgres-database-providers/neon/), la que ya usamos [L].
- Hay que apagar su caché de 60 s, o la mesa vería datos viejos al guardar [L].

## Plan

1. Crear Hyperdrive sin caché contra la rama `dev` y repetir allí la prueba de dos celulares.
2. Pasar las lecturas públicas, después la mesa y al final cuentas, correos y sorteo. Python sirve el resto.
3. Las 18 migraciones quedan en Alembic, que no necesita el servidor [C]; `models.py` sigue siendo el esquema.
4. La suite sigue en Python como juez: 384 pruebas no tocan piezas internas (`hechos.md`, 14), pero hay que llevarlas de `TestClient` a HTTP.

## Riesgos y lo que no resuelve

- **Contraseñas del equipo.** `node:crypto` no trae argon2 en `workerd` [M]. En JavaScript puro tarda 0,45 s, contra 0,08 nativo [M]. Exige el plan pago [L].
- `/live` y el vigilante de correos necesitan un Durable Object o un cron, en cualquier lenguaje.
- Neon gratis se agota hacia el día 17 si algo la consulta cada minuto; Launch, unos 19 USD.
- No porté sorteo, poomsae, ranking ni Firebase, ni medí en la red de Cloudflare.

## Supabase, si seguimos en Render

Poco. No despierta a Render ni quita consultas repetidas. El login ya es de Firebase, y su tiempo real pide que el navegador hable con la base, con permisos por fila y datos de menores. Gratis no tiene tope de horas, pero se pausa tras una semana quieta y no guarda copias; Pro cuesta 25 USD (`plataformas.md`). Desde Render exige su pooler de sesión o pagar IPv4. Conviene si se quieren archivos y copias diarias juntos.

## Qué me haría abandonar

- **TypeScript:** que Python en Workers pase la suite con CPU y arranque aceptables; no habría que reescribir. O que Kike no vaya a tocar el backend.
- **Neon:** que `FOR UPDATE` falle a través del Hyperdrive real, o que un Durable Object por torneo pase a ser dueño de los datos.
