# Postura C: un Durable Object por torneo, como único escritor

## Tesis

Hoy cada escritura del torneo bloquea su fila en Postgres [C, `lock_tournament_or_404`]. Ya es un escritor único, pagado con viajes. Un Durable Object es eso con su SQLite al lado.

No propongo mudar todo. El objeto es dueño **solo del día**: nace en `start` y devuelve el torneo en `finish`. Son 18 de las 50 escrituras [C, mi cuenta]. Atletas, cuentas, clubes, inscripciones y pesaje siguen en Postgres.

## Lo que construí y medí

283 líneas de TypeScript en `/tmp/c-3/`: rounds, retiro, llave, resumen, `/live` y SSE.

- **Mismas respuestas.** 879 acciones al azar en tres torneos jugados hasta el final y 1.239 lecturas contra Python: cero diferencias [M, `juego.py`]. No comparé horas, ids de round ni formato de los `422`.
- **Guardar**, cuatro mesas, 0,5 CPU, base de Python a 2,4 ms [M, `carga.py`, p95 en ms, dos corridas]:

| Público | Python con foto | Objeto en `workerd` | Objeto en `wrangler dev` |
|---|---|---|---|
| Nadie | 65 y 70 | 5 y 5 | 12 y 21 |
| 300 páginas/s | 73 y 72 | 4 y 5 | **209 y 177** |
| 100 páginas/s y 500 pantallas | 202 y 145 | 32 y 32 | 133 y 87 |

`wrangler dev` pierde con 300 páginas; `workerd` es el mismo código sin su proxy ni trazas [S: la causa]. **Ninguna columna incluye la red de Cloudflare ni su réplica.**

- **Matarlo.** 19 `SIGKILL` en plena carga: 106 rounds confirmados, cero perdidos, cero repetidos. Vuelve en 51 ms; Python, en 2,3 s [M, hechos 13]. Si aborta solo el objeto, 500 pantallas vuelven en 1,05 s [M, `matar.py`]. Es disco local.
- **Alarma.** Pedida antes de matarlo, corrió sola al volver [M].
- **Vuelta atrás.** Cada cambio se copia a Postgres: 3 ms de atraso. Con la copia caída se siguió guardando [M, `atraso.py`]. Python sobre esa copia dio 60 de 60 lecturas iguales, dos veces [M].

## Qué no puede copiar Python en Render

La foto en memoria iguala lo que nota el público. Esto no:

- un solo dueño garantizado, sin dos procesos solapados en un despliegue;
- confirmar cuando [tres de cinco réplicas](https://blog.cloudflare.com/sqlite-in-durable-objects/) recibieron el cambio, sin viajes en el código [L];
- volver un torneo solo a [cualquier punto de 30 días](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/) [L; no funciona en local].

## Plan

1. Publicar `dev` y afinar Python.
2. Portar las 18 escrituras. El simulador, llevado a HTTP, corre contra los dos.
3. En sombra: Python manda, el objeto repite y se compara.
4. Un torneo de prueba manda desde el objeto, con copia a Postgres.
5. Uno real. Volver es congelar el objeto, vaciar la copia, **adelantar las secuencias** (`round_scores` quedó en 574 con máximo 757 [M]) y apuntar a Render.

## Qué gana cada uno

- **Mesa:** reinicios casi invisibles. Los 60 ms no los notará.
- **Público:** nada que la foto no dé.
- **Kike:** mismo contrato, otra URL.
- **Abel:** deshacer un desastre sin tocar otros torneos.
- **Pacha:** en ese tramo, sin bloqueos, pool ni sondeo.

## Riesgos

- **Ubicación.** `enam` es [sugerencia, y no se muda](https://developers.cloudflare.com/durable-objects/reference/data-location/) [L]. Latencia desde Vercel: sin medir.
- **Topes.** [1.000 pedidos por segundo por objeto, orientativo, y 10 GB](https://developers.cloudflare.com/durable-objects/platform/limits/) [L]. El torneo pesa 160 KB [M]. Con las 58 llamadas de hoy se llena a 17 páginas por segundo: hace falta el resumen.
- **Costo.** Gratis son [100.000 pedidos al día](https://developers.cloudflare.com/durable-objects/platform/pricing/) [L]: 17 minutos a 100 por segundo. Pago: 5 USD al mes más 0,30 por jornada [cuenta], **sumados** a Render y Neon.
- **Esquema.** Cada objeto [migra al despertar](https://developers.cloudflare.com/durable-objects/best-practices/rules-of-durable-objects/) [L]; durar un día lo acota.
- **Caídas.** [Hasta 22 % de errores](https://blog.cloudflare.com/cloudflare-service-outage-june-12-2025/) el 12/6/2025 [L].
- **Encierro** y dos lenguajes. Solo las reglas son portables.

## Qué no resuelve

- **Lo que cruza torneos.** Un objeto no consulta a otro. CI único, cuentas y búsqueda quedan en Postgres.
- **Nombre y club** se editan con el torneo en curso [C]: hay que congelarlos o avisar.
- **Roles.** Una baja exige avisar al objeto: sin construir.
- **Ids.** `/matches/{id}` no dice el torneo: usé un índice aparte. Los de round necesitan un bloque reservado.
- **Informes y depurar:** SQL sobre la copia, con atraso.
- **Menores.** No copié CI, nacimiento ni peso; sí nombre y club.
- **La suite** parchea Python: aquí no sirve.
- **La mesa sin señal** y las reglas en duda.

## Qué me haría abandonarla

- Desplegado, un p95 desde Vercel mayor que el de Python.
- Una diferencia sin explicar en la sombra.
- Que nadie haya sufrido un reinicio o un bloqueo en un torneo real. **Hoy no hay evidencia de que pasara:** ese es mi mayor hueco.
