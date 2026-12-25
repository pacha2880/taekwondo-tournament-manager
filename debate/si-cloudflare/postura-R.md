# Postura R: Rust, y todos los datos en un objeto de Cloudflare

**[M]** medido, **[L]** leído, **[C]** código, **[S]** supuesto. Todo local (`/tmp/r-4`), sin red ni réplica de Cloudflare.

## Lenguaje: Rust

Las reglas ya existen en Rust como núcleo puro: entra una llave, salen escrituras. Corrió igual sobre dos bases. Un estado nuevo sin tratar no compila.

**El hueco:** la rapidez no es el argumento. Casi todo el JSON lo arma SQLite, así que TypeScript con las mismas consultas andaría parecido [S].

## Base: un solo Durable Object, llamado `unica`

Elijo un objeto con SQLite para toda la federación, no uno por torneo. Así siguen valiendo las claves foráneas, el carnet único, el atleta en varios torneos y el ranking. La base entera ocupa 0,5 MB [M] y el tope es [10 GB](https://developers.cloudflare.com/durable-objects/platform/limits/) [L].

La documentación lo llama [antipatrón](https://developers.cloudflare.com/durable-objects/best-practices/rules-of-durable-objects/) porque no escala [L]. Lo acepto por el tamaño.

**El `FOR UPDATE`.** `record` no tiene ningún `await`: nadie entra entre leer y escribir. `transaction_sync` deshace todo si algo falla.

**Por qué no D1.** Hay que leer, decidir y mandar un `batch()` que falle si cambió la versión del torneo. Es fácil olvidarlo y reintenta mucho.

## Lo medido [M]

| Dos pedidos simultáneos | Mismo round dos veces | Dos combates que alimentan al mismo |
|---|---|---|
| Objeto | 40 de 40: un `201` y un `409` | 0 de 7 perdidos |
| D1 con versión | 40 de 40, igual | 0 de 7 |
| D1 sin versión | un `201`, y `500` o `409` | **5 y 4 de 7 perdieron un ganador** |

Con ocho mesas a la vez, el objeto no reintenta; D1 llegó a siete intentos de ocho permitidos.

| p50 | Rust y objeto, `workerd` directo | En `wrangler dev` | Python de hoy, base a 2,4 ms |
|---|---|---|---|
| Guardar un round | 1,4 a 1,8 ms | 5 ms | 55 ms |
| Categorías con inscritos | 1,4 a 1,6 ms | 8 ms | 34 ms |
| Inscripciones del torneo | 3,3 a 3,5 ms | 14 ms | 1.022 ms |

No es justa con Python: buena parte son consultas de más y distancia a la base.

- **Lecturas:** 195 rutas dieron el mismo JSON que Python.
- **Escrituras:** de 362 pedidos al azar, 358 iguales. De los otros 4 miré 3: revisan el formato antes que el permiso.
- **Un hilo:** guardar con 10 a 20 páginas de hoy por segundo, p95 de 22 a 28 ms. Veinte son 1.204 lecturas y pasan el límite orientativo de 1.000 [L]. Con un pedido por página, 300 por segundo: 3 ms.
- **Tamaño:** 1,44 MB, 0,48 comprimido. El tope es [64 MiB sin comprimir en los dos planes](https://developers.cloudflare.com/workers/platform/limits/) [L].
- **Arranque:** primer pedido en 15 a 35 ms; el límite es 1 s [L].
- **Compilar:** 36 s desde cero, 14 tras tocar una línea.
- **Bibliotecas:** RS256 funciona (1 ms). argon2 gasta 180 ms de CPU: **no entra en los 10 del plan gratis**. `sqlx` no compila; `lettre` por SMTP, como lo probé, tampoco. El correo sale por HTTP a Brevo [C].

## Plan

1. Un resumen por torneo, para que la página deje de hacer 61 llamadas.
2. Portar todo a Rust, con la suite HTTP de juez.
3. Copiar Postgres. `pasa.py` (48 líneas) pasó 4.705 filas. Los `ENUM` van a `CHECK`, las fechas a texto con formato exigido, los decimales a enteros por 10.000.
4. Ensayar la vuelta. Tras la partida, devolví el objeto a Postgres: 4.934 filas en 0,23 s, **cero distintas** de la base que jugó Python (de `finished_at` comparé solo que existiera) [M].
5. Cortar entre torneos, con Postgres guardado y una copia diaria fuera de Cloudflare.

## Riesgos

- **Datos de menores:** la ubicación por cercanía es una sugerencia; la [jurisdicción `us`](https://developers.cloudflare.com/durable-objects/reference/data-location/) sí obliga [L]. Mi prototipo usó la sugerencia.
- **Todo junto:** un error, o volver a un punto de [30 días](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/) [L], afecta a todos los torneos.
- **Migraciones:** sumar un valor a un `CHECK` obliga a rehacer la tabla. Tres migraciones de hoy usan `ALTER TYPE` [C].
- **SQLite no es Postgres:** `lower('ÑANDÚ')` da `ÑandÚ` [M]; `team.py` lo usa para nombres repetidos [C].
- **Atarse:** los datos salen fácil; el objeto y las consultas se reescriben.

## Qué no resuelve

La mala señal de la mesa ni la distancia entre Vercel y el objeto. No probé generar el OpenAPI desde Rust, ni poomsae, sorteo o correos.

## Qué me haría abandonar cada mitad

- **Rust:** que Pacha o Kike necesiten leer y tocar el backend a mano, o que TypeScript pase la misma prueba con menos código.
- **El objeto:** p95 desplegado mayor a 100 ms al guardar, más de 500 pedidos por segundo sostenidos, o informes hechos con herramientas de Postgres. Entonces, Neon.

## Supabase, si nos quedamos en Render

Poco. Es Postgres: cambia la conexión, por el pooler en modo sesión. Suma un panel cómodo y quita el tope de 100 CU-hora de Neon [L]. No arregla las consultas de más; su login y tiempo real repiten lo que hay [C]. El gratis se pausa tras una semana y [no trae copias](https://supabase.com/docs/guides/platform/backups) [L]: con datos de menores, no. Pro cuesta 25 USD, con copia diaria. Antes arreglaría el vigilante que mantiene despierta a Neon.
