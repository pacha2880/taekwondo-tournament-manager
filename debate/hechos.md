# Hechos y medidas

25 de diciembre de 2026. Código medido: `dev` en `43243b9`. Cada línea dice de dónde sale:
**[M]** medido aquí · **[L]** leído en la fuente enlazada · **[C]** leído en el código · **[S]** supuesto, sin comprobar.

## 1. Quién llama a la API

- **[C]** El navegador nunca llama a la API. El frontend de Kike (Next 16 en Vercel, commit `1b345d9`) la llama desde su servidor,
  tanto en lo público (`src/lib/api/public.ts`) como en el admin (`src/lib/session.ts`). El camino es
  teléfono → Vercel → Render → Neon.
- **[C]** Lo público pasa por `"use cache"` de Next, 2 s (`revalidate: 2, expire: 4`), en la memoria de **cada instancia** de Vercel, y las páginas de un torneo en curso se refrescan cada 5 s
  (`live-refresh.tsx`). El comentario de `public.ts` espera «cerca de un pedido por recurso cada pocos segundos, mire quien mire».
- **[L] Corregido en la vuelta 2:** eso no está asegurado. En serverless esas entradas [«typically don't persist across requests»](https://nextjs.org/docs/app/api-reference/directives/use-cache), porque cada
  pedido puede caer en otra instancia; para compartirlas está `use cache: remote`. **[S]** Cuánto acierta hoy: nadie lo midió. Se sabe contando pedidos en Render con gente mirando.
- **[L]** Las funciones de Vercel corren por defecto en Washington (`iad1`): [Vercel, regiones](https://vercel.com/docs/functions/configuring-functions/region.md).
  **[S]** Que el proyecto de Kike siga en ese valor: no hay `vercel.json` en el repo y no se vio el panel.
- **[C]** **Las páginas piden de a una llave.** La página pública de un torneo en curso hace `getBracket` por cada categoría con llave, todas a la vez
  (`tournament-detail.tsx`, `fetchCategoryStats`); la portada hace lo mismo por cada torneo en curso (`tournament-list.tsx`,
  `fetchLiveStats`); en pesaje pide `getRegistrants` por cada categoría con inscritos; el admin repite el patrón
  (`admin/(panel)/torneos/[id]/page.tsx`) **sin caché**.
- **[C]** El frontend publicado todavía no usa `/live` ni `/live/stream`: están en `dev` desde la 0.11.0 y no en producción.

## 2. El torneo de prueba

`medidas/sembrar.py` lo arma por la API con semilla fija: 400 atletas, 20 clubes, tres torneos terminados, uno en pesaje y uno en curso con
300 inscritos.

- **[M]** El torneo en curso: 242 categorías, 336 inscripciones, 124 categorías con inscritos, **58 llaves**, 200 combates. La base entera pesa 9,6 MB.
- **[S]** 300 es el tamaño que el propio repo usa como referencia (`docs/BACKLOG.md`, «300 inscritos»). No se vio un torneo real cargado.
  El reparto de edades, grados y pesos es inventado, así que el número de llaves puede variar.

## 3. El servidor duerme

- **[M]** Primer `GET /health` con el navegador el 25/12, 16:57 UTC: `dev` tardó como mucho **23 s** en responder y producción **38 s**. Una muestra de cada uno.
  Los dos estaban dormidos. Los dos dicen `0.10.0` (`app/version.py` de `dev` todavía dice eso).
- **[L]** El plan gratis de Render duerme tras 15 min sin tráfico, despertar «toma cerca de un minuto», da 750 h al mes por cuenta y una sola
  instancia: [Render, free](https://render.com/docs/free). CPU: **0,1** en Free y **0,5** en Starter, 512 MB los dos:
  [planes](https://render.com/docs/compute-plans). Starter cuesta **7 USD al mes** y no duerme: [precios](https://render.com/pricing).
- **[M]** Parte de la espera es de la app. `alembic upgrade head` sin nada que migrar más `import app.main` (`medidas/arranque.py`):

  | CPU | alembic | importar | suma |
  |---|---|---|---|
  | 1 | 0,4 s | 0,9 s | 1,3 s |
  | 0,5 | 0,8 s | 1,9 s | 2,7 s |
  | 0,1 | 5,1 s | 10,7 s | 15,8 s |

  **[S]** Que Render aplique el límite de 0,1 también durante el arranque. Si no lo hace, la parte de la app es menor.
- **[L]** Neon gratis también duerme, a los 5 min, y no se puede apagar en ese plan; despertar toma «unos cientos de milisegundos». Da 100 CU-hora al mes:
  [precios](https://neon.com/pricing), [latencia](https://neon.com/docs/connect/connection-latency).
- **[C]** `docs/DECISIONS.md` y `docs/BACKLOG.md` ya dicen que el día del evento hacen falta 0,5 CPU o más y un plan que no duerma.

## 4. Un atasco que deja al servidor sin responder

**[M]** `medidas/estancamiento.py` lanza a la vez los mismos pedidos que la página de Kike contra una copia local. «Atascado» es sin respuesta a los 12 s.

| Servidor | Estado | 58 llaves juntas | 127 listas juntas |
|---|---|---|---|
| `dev` tal cual | recién arrancado | atascado 3 de 3 | atascado 3 de 3 |
| `dev` tal cual | ya usado | atascado 2 de 3 | atascado 3 de 3 (una, a medias) |
| `dev` tal cual, 0,5 CPU | ya usado | atascado 2 de 3 | atascado 3 de 3 |
| Pool de 40 conexiones | recién arrancado | 0,8 s | atascado 3 de 3 |
| A lo sumo 12 pedidos a la vez | recién arrancado | 0,7 s | 0,8 s |
| A lo sumo 12 pedidos a la vez, 0,5 CPU | ya usado | 1,4 s | 1,5 s |

- **Por qué [C, M].** Cada endpoint es `def`: FastAPI lo corre en uno de 40 hilos y la sesión retiene una conexión desde la primera consulta hasta
  después de validar la respuesta, que necesita **otro** hilo. El pool es el de fábrica: 5 conexiones más 10 (`app/database.py`). Con 15 pedidos esperando
  un hilo para validar y los 40 hilos esperando una conexión, nadie avanza hasta que el pool se rinde a los 30 s, con `500`
  (`QueuePool limit of size 5 overflow 10 reached, connection timed out, timeout 30.00`; en Postgres, las conexiones quedan `idle in transaction`).
- No es de CPU ni de lenguaje: es de concurrencia. Lo evita limitar los pedidos en vuelo, o no retener la conexión.
- **[S]** Que pase igual en Render. No se probó contra los servicios reales porque los usa gente; depende de que Vercel mande los pedidos en paralelo y de
  que Render no los encole. Producción tiene hoy pocos torneos con llaves, y eso explicaría que nadie lo haya visto.
- Agrandar el pool solo mueve el límite. Tampoco alcanza igualar hilos y conexiones: con 15 y 15 también hubo `TimeoutError`.

## 5. Dónde se va el tiempo

**[M]** `medidas/consultas.py` y `medidas/http_medida.py`, Python 3.10, base local a 0,06 ms, de a un pedido:

| Ruta | Consultas | p50 | CPU de Python | KB |
|---|---|---|---|---|
| `/tournaments` | 1 | 2,7 ms | 1,9 ms | 1,8 |
| `/categories?tournament_id=` (242) | 4 | 14 ms | 13 ms | 87 |
| `/categories?...&has_registrants=true` | 5 | 12 ms | 11 ms | 44 |
| `/categories/{id}/bracket` (16 lugares) | 21 | 11 ms | 9 ms | 7 |
| `/tournaments/{id}/podiums` | 7 | 27 ms | 30 ms | 41 |
| `/areas/{id}/queue` | **102** | 52 ms | 43 ms | 31 |
| rehacer la foto de `/live` | **92** | 70 ms | – | 72 |
| `/live` ya hecha | 0 | 1,7 ms | 0,8 ms | 72 |
| `/athletes` (400) | 21 | 23 ms | 22 ms | 85 |
| `/registrations?tournament_id=` | **325** | 209 ms | 195 ms | 257 |
| `/registrations` (todas; la usa la lista de torneos del admin) | **426** | 345 ms | 314 ms | 1.024 |

- Con la base al lado, entre 60 y 80 % del tiempo es Python, no Postgres.
- Tres rutas hacen una consulta por fila (N+1): inscripciones (el atleta de cada una), cola y foto en vivo.
- Faltan índices en `categories.tournament_id` y `registrations.category_id`; con 1.300 filas el recorrido completo tarda 0,13 ms, así que hoy no importa.

### La página entera, según la CPU

**[M]** `medidas/paginas.py`, con el límite de 12 pedidos a la vez para que no se atasque y la base local:

| Página | Pedidos | CPU por carga | 0,1 CPU (gratis) | 0,5 CPU (7 USD) | 1 CPU |
|---|---|---|---|---|---|
| Torneo en curso | 61 | 0,44–0,83 s | **8,7 s** | 1,0 s | 0,6 s |
| Torneo en pesaje | 129 | 0,51–0,95 s | 9,4 s | 1,7 s | 1,9 s |
| Una llave | 5 | 0,06–0,08 s | 0,7 s | 0,12 s | 0,07 s |

- En la de pesaje parte del tiempo es del cliente de prueba, que abre 127 conexiones en el mismo equipo.
- Con al menos una persona mirando, la página del torneo se pide cada 2 a 5 s: son 0,09 a 0,22 s de CPU por segundo. **Con 0,1 CPU no alcanza; con 0,5, sí.**
- Un solo endpoint de resumen (`/sql/tournaments/{id}/summary` del prototipo: pendientes y jugados por llave) responde en 2,5 ms con **1,5 ms de CPU**, en
  lugar de 58 pedidos y unos 400 ms. Exige que Kike cambie una llamada.

### La pantalla en vivo

**[M]** `medidas/en_vivo.py`: 500 pantallas por SSE, un round por segundo durante 15 s, todas las entregas hechas. Sin límite de CPU, p95 0,26 s y 3 % de un núcleo;
con 0,5 CPU, p95 0,29 s. El guion simula una sola área con hasta 15 combates en cola.

## 6. El mismo JSON en Python y en Rust

**[M]** `medidas/lenguajes.py`: tres rutas en cuatro variantes; se comprobó que las cuatro devuelven el mismo JSON en 60 rutas (el orden de los combates de una llave
no está fijado hoy y se ignoró). El Rust es axum + sqlx (`prototipos/rust`) con las mismas consultas que «SQL a mano» (`prototipos/consultas.sql`).

CPU por pedido, base local, de a uno:

| Ruta | Hoy | Python, carga junta | Python, SQL a mano | Rust |
|---|---|---|---|---|
| Categorías con inscritos | 11,2 ms | – | 2,7 ms | 0,4 ms |
| Una llave de 8 | 7,4 ms | 5,7 ms | 2,2 ms | 0,3 ms |
| Inscripciones del torneo | **175 ms** | 33 ms | 7,9 ms | 1,2 ms |

Tiempo de respuesta (p50) según lo lejos que esté la base:

| Inscripciones del torneo | base local | 2,4 ms | 6,5 ms | 31 ms |
|---|---|---|---|---|
| Hoy | 173 ms | 1.156 ms | 2.584 ms | 10.698 ms |
| Python, carga junta | 28 ms | 54 ms | 87 ms | 249 ms |
| Python, SQL a mano | 11 ms | 26 ms | 43 ms | 137 ms |
| Rust | 4 ms | 16 ms | 33 ms | 129 ms |

| Una llave de 8 | base local | 2,4 ms | 6,5 ms | 31 ms |
|---|---|---|---|---|
| Hoy | 9,5 ms | 52 ms | 118 ms | 488 ms |
| Python, SQL a mano | 4,1 ms | 18 ms | 40 ms | 164 ms |
| Rust | 1,6 ms | 19 ms | 44 ms | 191 ms |

- Lectura: de «hoy» a «carga junta» son unas líneas de código y dan 5 veces menos CPU en inscripciones. De «SQL a mano» a Rust son 6 a 8 veces menos CPU.
- **Con la base a unos milisegundos, Rust y Python con SQL a mano tardan casi lo mismo:** manda el número de viajes a la base.
- Con 0,5 CPU y 20 pedidos a la vez, una llave: hoy 540 ms, SQL a mano 164 ms, Rust 32 ms.
- El prototipo de Rust no verifica el token en inscripciones y no tiene las reglas de escritura. Son lecturas, que es donde Rust menos arriesga.
- **[S]** La distancia real entre Render y Neon. `docs/DECISIONS.md` dice que los dos están en Ohio; lo normal en una misma región son 1 a 3 ms, sin medir aquí.

## 7. Lo que habría que migrar

**[C, M]** 91 operaciones en 65 rutas, 7.550 líneas en `app/` (3.411 en `services/`), 18 migraciones y 13.316 líneas de pruebas. 47 líneas de `app/` tocan bloqueos de filas o de torneo.

- *(Corregido en la sección 14: la suite sirve de juez más de lo que dice esta línea.)* La suite (475 pasan, 32 se saltan en SQLite; 3 min 8 s aquí) usa `TestClient` y **parchea módulos de Python** (reloj, sorteo, claves de Firebase, sesiones). Sirve de oráculo para otro lenguaje solo la
  parte que habla HTTP: el simulador y sus invariantes, que por regla no importan `app`, pero que hoy corren en el mismo proceso.
- El OpenAPI es el contrato: de ahí salen los tipos de Kike. Textos, `operationId`, tags y los `422` en español habría que reproducirlos.
- En memoria del proceso viven la versión, la caché y el sondeo de `/live`, y el vigilante de correos (`app/services/live_board.py`, `live_stream.py`, `closing_emails.py`).
- El ritmo del proyecto es alto: 356 commits desde el 25/10 en esta rama (401 desde el principio) y seis versiones menores en un mes (0.8.0 a 0.14.0 entre el 24/11 y el 16/12).
- Producción está en 0.10.0 y `dev` lleva 0.11.0 a 0.14.0 sin publicar.

## 8. Guardar un round mientras el público mira

**[M]** `medidas/mesa.py`, sobre una copia de la base: 0,5 CPU, una mesa que guarda un round tras otro cada 0,4 s (90 a 100 por corrida, ningún error) y la página pública del torneo en
curso rehecha cada 2 s. «Fila aparte» es que las escrituras no esperan detrás de las lecturas.

| Servidor | p50 | p95, base local | p95, base a 2,4 ms | La página tarda |
|---|---|---|---|---|
| Nadie mirando | 13 ms | 25 ms | 69 ms | – |
| Límite de 12 | 15 ms | **389 a 827 ms** (3 corridas) | 728 ms | 1,1 s |
| Límite de 12 y fila aparte | 16 ms | 363 a 390 ms (2) | 354 ms | 1,1 s |
| Límite de 3 lecturas y fila aparte | 15 ms | 97 a 127 ms (3) | 95 ms | 0,9 s |
| 58 llaves, Python con SQL a mano | 14 ms | 139 a 190 ms (2) | 144 ms | 0,3 s |
| 58 llaves servidas por Rust, escritura en Python | 13 ms | 17 a 18 ms (2) | 73 ms | 0,1 a 0,2 s |
| Un resumen en Python en lugar de las 58 | 13 ms | 16 a 18 ms (2) | 68 ms | 0,02 a 0,05 s |

- **Con el resumen, hasta 0,1 CPU (la del plan gratis) dio p95 de 207 ms** con la base a 2,4 ms, máximo 787 (una corrida).
- El límite de 3 con fila aparte no necesita que Kike cambie nada. A las escrituras también hay que ponerles un tope, más chico que el pool; el guion no lo hace porque la mesa es una sola.
- La fila aparte solo cubre escrituras: lo que la mesa **lee** (su cola, el combate) sigue detrás del público.
- El guardado con la base a 2,4 ms cuesta 56 ms aun sin nadie: son viajes a la base, no lenguaje.
- **[M]** Iniciar un torneo de 300 inscritos (`medidas/iniciar.py`, 0,5 CPU): 0,5 s con la base al lado, 1,3 s a 2,4 ms, 3,1 s a 6,5 ms, siempre con 0,26 a 0,30 s de CPU. También son viajes.
- **[S]** Una sola mesa y una sola página. Con cuatro áreas, admin sin caché y varias páginas abiertas la carga es mayor.

## 9. El vigilante de correos y la base gratis

- **[C]** `watch` (`app/services/closing_emails.py`) consulta la base cada 60 s, haya o no correos configurados.
- **[L]** Neon se suspende tras 5 minutos sin consultas; el plan gratis da 100 CU-hora por proyecto y al agotarse suspende el cómputo hasta el mes siguiente o hasta pagar
  ([planes](https://neon.com/docs/introduction/plans), [ciclo de vida](https://neon.com/docs/introduction/compute-lifecycle)).
- **Cuenta:** un servidor que no duerme mantiene a Neon despierto: 0,25 CU × 730 h = 182 CU-hora al mes. Las 100 se acaban **hacia el día 17**. Hoy no pasa porque el Render gratis también duerme.
- Salidas: que `watch` duerma hasta el próximo cierre o reintento (código), o Neon Launch, que por uso serían unos 19 USD al mes.
- **[S]** Si `dev` es una rama del mismo proyecto de Neon que producción, el tope es compartido. El README sugiere que sí; no se vio el panel.

## 10. Lo que el lenguaje habría evitado

- **[M]** De los 50 commits `fix:` desde octubre, Rust habría impedido **7**, y 2 a medias (lectura de un agente en la vuelta 1; la clasificación es suya). Dieciséis eran de bloqueos, consultas o estado oculto.
- **[M]** `medidas/guardia_de_bloqueos.py` anota cada escritura hecha sin el torneo bloqueado. En la vuelta 1 vio 5.274 escrituras con bloqueo en la suite entera y marcó los tres bloqueos quitados a propósito.
  Quien coordina lo repitió quitando el de `record_round`: lo marcó. No ve un estado revisado antes de bloquear ni lo que las pruebas no ejecutan.
- **[C]** 41 de los 50 endpoints de escritura llegan a un bloqueo; los otros 9 son login, clubes, cuentas, usuarios del equipo y crear torneo.
- **[M]** Memoria del proceso en nativo: 86 MB al importar, 116 tras usar 18 rutas, 150 a 159 en un inicio de sesión del equipo (argon2 pide 64 MiB), 13 MB el prototipo de Rust.
- *(Corregido en la sección 14.)* **[M]** Solo 5 de los 52 archivos `test_*.py` no dependen de piezas internas de la app: el resto no sirve tal cual como oráculo para otro lenguaje.

## 11. Cuando muchas páginas llegan a Python

**[M]** Vuelta 2, `prototipos/avalancha/`: 0,5 CPU, base a 2,4 ms, cuatro mesas guardando, páginas a ritmo fijo, sin ninguna caché delante. Cien por segundo son 500 personas refrescando cada 5 s.

| Lo que pide la página | Páginas por segundo | p95 al guardar | CPU del límite |
|---|---|---|---|
| Nada | 0 | 66 ms | 9 % |
| Foto en memoria, un pedido | 300 | 74 y 106 ms | 28 a 32 % |
| Foto detrás de las 61 llamadas de hoy | 20 | 89 ms (1) | 32 % |
| Resumen en SQL, tres pedidos | 20 | 152 y 190 ms | 78 a 80 % |
| Resumen en SQL, tres pedidos | 40 | **4.502 y 5.591 ms** | 100 % |
| Resumen en SQL solo | 100 | 108 ms (1) | 63 % |
| Worker con Durable Object delante, un pedido | 300 | 81 ms (1) | 30 % |

- Dos agentes no coinciden en la foto con las 61 llamadas: con 20 páginas **abiertas** pidiendo a la vez, uno midió 459 a 615 ms al guardar; a **ritmo fijo**, otro midió 89. Son cargas distintas y no se reconcilió.
- **[M]** Armar la foto cuesta 37 a 40 ms de CPU y 14 consultas, a lo sumo una vez por segundo. 63 rutas dieron el mismo JSON que hoy, salvo el orden de los combates.
- **[M]** La foto no cubre el pesaje: 2 de 129 pedidos.
- **[M]** La página de hoy baja 171 KB de JSON; el resumen de la foto, 48 KB, o 2,9 KB comprimido.
- **[L]** Render Hobby incluye [5 GB de salida al mes](https://render.com/docs/outbound-bandwidth); sin tarjeta, al pasarse apaga los servicios hasta fin de mes. `app/` no comprime [C]; el personal de Render dijo en su
  [foro](https://community.render.com/t/disable-brotli-compression/535) que su proxy comprime solo si el cliente lo pide. **[S]** Cuánto pesa de verdad cada página en la cuenta: no se vio.
- **[L]** La CDN de Vercel acepta en la respuesta de una función `s-maxage`, `stale-while-revalidate` y [`stale-if-error`](https://vercel.com/docs/caching/cache-control-headers): ante un error o fallo de red entrega la copia
  anterior. Es por región y puede desalojarse. Nadie lo probó.
- **[C]** `load` en `public.ts` guarda el error en lugar del último dato bueno, y `client.ts` espera hasta 90 s antes de rendirse.

## 12. Las reglas en otro lenguaje

- **[M]** `prototipos/reglas_rust/`: rounds, retiro, deshacer, llamado, inspección, corrección, avance y medallas de llave, 319 líneas de Rust. Contra las funciones reales de Python: 453.000 acciones al azar y todas las llaves
  de 2 y 4, cero diferencias. De ocho errores metidos a propósito se vieron los ocho; uno solo al dirigir el azar.
- **[M]** `POST /matches/{id}/rounds` entero en Rust, con token, rol, bloqueo y `422`: 263 pedidos de juego iguales. En formato y permisos, 93 de 284 salieron distintos en la primera pasada y 36 de 309 en la segunda, 35 de ellos
  por JSON roto o `NaN`.
- **[M]** Guardar un round con la base a 2,4 ms: p50 de 23 ms en Rust contra 68 a 73 en Python, **por hacer menos viajes**. Arranque: 0,01 a 0,03 s contra 1,7.
- **[M]** El mismo núcleo en Python puro (`prototipos/nucleo_python/`): 335 líneas, cero diferencias en 198.000 acciones, los mismos 7 avisos al agregar un estado. Las reglas que el celular necesita: 53 líneas de TypeScript.
- **[M]** En WebAssembly, el núcleo de Rust pesa 64 KB y repitió 16.800 torneos sin diferencias.
- Sin portar: poomsae, Festival, ranking, sorteo, token de Firebase, correos. **[M]** Cuando Rust escribe, el `/live` de Python no se entera.

## 13. La mesa y la señal

- **[C]** `match-score-form.tsx` llama a `addRound` sin atrapar un fallo de red. **[S]** Sin señal al guardar, la mesa vería una pantalla de error y perdería los puntos escritos; no se probó en un navegador.
- **[C]** No hay evidencia escrita de que la señal haya impedido cargar un round: `docs/DECISIONS.md` habla de rounds **reenviados** porque se perdió la respuesta, y `round_number` lo resuelve.
- **[M]** En el torneo de prueba, cada área tiene de 10 a 18 combates listos para pelear.
- **[M]** Matar Python deja sin pantalla a los 100 espectadores que lo miran directo; el proceso vuelve a dar la foto en 2,3 a 2,4 s, sin contar migraciones ni a Render.

## 14. Guardar y volver a ver, con el panel del admin abierto

**[M]** Vuelta 3, `prototipos/copia/corregida/`, `panel/` y `guardar_rapido/`: 0,5 CPU, base a 2,4 ms, cuatro mesas guardando una vez por segundo cada una. Tras guardar, la página de la mesa hace cinco lecturas:
categoría, llave, inscripciones, torneo y podios (`admin/(panel)/categorias/[id]/page.tsx`) [C].

| Servidor | Quién más está | p95 al guardar | Guardar y volver a ver |
|---|---|---|---|
| Hoy | nadie | 65 ms | 249 ms (p95, ya con inscripciones juntas) |
| Hoy | el panel del admin cada 10 s | **831 y 836 ms** | 1.692 ms (p95) |
| A lo sumo 3 lecturas a la vez (92 ms); además, inscripciones juntas (110 y 865) | lo mismo | 92 y 110 ms | 865 ms (p95) |
| Resumen e inscripciones juntas | lo mismo | 64 ms | 232 ms (p95) |
| Copia sobre las 61 llamadas de hoy | 20 páginas públicas por segundo, sin panel | 65 a 77 ms | – |
| Lo mismo, con inscripciones juntas | 20 páginas por segundo y el panel, que ya usa el resumen, cada 10 s | – | 1.036 ms (**mediana**), 1.285 (p95) |
| Resumen y copia | 20 y 40 páginas por segundo, panel cada 10 s | – | 155 y 158 ms (**mediana**); 273 y 265 (p95) |
| Resumen sin copia | 40 páginas por segundo | 5.397 y 7.404 ms | – |

- Otros dos agentes lo repitieron con sus guiones, **con la copia puesta**: panel de hoy cada 5 s, 742 y 936 ms al guardar; panel de hoy cada 10 s con 20 páginas públicas por segundo, 878 y 910, y con el resumen 155 y 163.
- Las filas con inscripciones juntas llevan además la llave cargada con sus rounds en una consulta (`cargas_juntas` en `avance.py`). La comparación de cierre muestra que eso no cambia el resultado.
- **[M]** El panel con sus 58 llaves servidas por Rust tardó 499 y 544 ms de mediana; con el resumen en Python, 394 y 412 (40 páginas por segundo, dos corridas; sin salida cruda en la rama).
- **[M]** La copia corta son 68 líneas, 81 con la regla de podios. Sin esa regla mostraba el podio viejo tras la final en todas las pruebas.
- **[M]** Guardar un round: 50 ms de p50 hoy, **22 con unas 40 líneas que hacen menos viajes**, 16 en Rust. Mismo resultado en 1.500 acciones y 40 pares simultáneos.
- **[M]** Inscripciones con la carga junta, una línea: de 973 a 44 ms.
- **[M]** Un Durable Object por torneo en local: 4 a 5 ms al guardar con 300 páginas por segundo en `workerd` directo, 177 a 209 en `wrangler dev`. Con 100 páginas por segundo y 500 pantallas en vivo, 32 ms contra 145 y
  202 de Python. Diecinueve muertes en plena carga y 106 rounds sin perder ninguno. No incluye la red de Cloudflare ni su réplica.
- **[M]** Portar poomsae, podios y ranking a Rust: 27 minutos hasta correr la suite, 506 de 507 pruebas; un validador de 510 líneas dio la misma respuesta que FastAPI en 14.856 de 14.886 pedidos.
- **[M]** Corrige la sección 10: de las 467 pruebas fuera del caos, 384 no llaman ni parchean piezas internas. La suite sirve de juez más de lo que se dijo.
- El arreglo del atasco (sección 4) entró a `dev` en el PR #59, después de estas medidas, con un tope de 12 pedidos con sesión a la vez. Las filas «hoy» ya se midieron con un tope de 12 equivalente.

### La comparación de cierre

**[M]** La corrió quien coordina, al final y tras una revisión sin contexto que pidió separar los cambios (`prototipos/copia/corregida/cierre.py`, `cierre_paginas.py` y `r_cierre.jsonl`; la primera pasada, `final.py` y `r_final.jsonl`).
0,5 CPU, base a 2,4 ms, cuatro mesas. El tiempo es **guardar un round y volver a ver la página**, medido en el servidor. «Resumen» es el resumen usado por la página pública y el panel, más las inscripciones en una sola consulta.

**Una página pública cada 2 s, siempre la del torneo.** Es lo que llegaría si todos miran esa página y la caché de Vercel los absorbe. Con gente repartida en llaves distintas llega más, aun con caché perfecta (tabla de abajo):

| Carga | Servidor | Mediana | p95 | CPU del límite | Abrir el panel |
|---|---|---|---|---|---|
| Suave: cada mesa guarda cada 6 s, panel cada 20 s | Hoy (2 corridas) | 0,8 y 2,1 s | **3,0 y 5,1 s** | 80 y 94 % | 5,1 y 6,9 s |
| | Resumen, sin copia (1) | 0,18 s | **0,35 s** | 14 % | 0,28 s |
| | Resumen y copia (1) | 0,17 s | 0,31 s | 14 % | 0,33 s |
| Dura: cada mesa guarda cada segundo, panel cada 10 s | Hoy (2) | 3,7 y 4,6 s | 4,9 y 9,3 s | 100 % | 10 y 13 s |
| | A lo sumo 3 lecturas a la vez, inscripciones juntas (1) | 1,6 s | 3,1 s | 100 % | 5,4 s |
| | Resumen, sin copia (2) | 0,18 y 0,18 s | 0,31 y 0,35 s | 62 y 68 % | 0,19 y 0,20 s |
| | Resumen y copia (3) | 0,17 a 0,19 s | 0,28 a 0,36 s | 59 a 70 % | 0,20 a 0,31 s |

**Más páginas por segundo, con el resumen y las inscripciones juntas**, una corrida cada una (19 rounds o menos en la suave). «Mezcla» es 70 % mirando una llave al azar y 30 % la página del torneo; la página de una llave
no usa el resumen.

| Carga de la mesa | Páginas por segundo | Copia | Mediana | CPU |
|---|---|---|---|---|
| Suave | 5, solo torneo | no | 0,18 s | 35 % |
| Suave | 10, solo torneo | no | 0,21 s | 59 % |
| Suave | 2, mezcla | no | 0,19 s | 30 % |
| Suave | 5, mezcla | no | 0,21 s | 59 % |
| Suave | 10, mezcla | no | **8,5 s** | 100 % |
| Suave | 10, mezcla | **sí** | 0,18 s | 36 % |
| Dura | 2, solo torneo | no | 0,18 s | 74 % |
| Dura | 5, solo torneo | no | **1,0 s** | 99 % |
| Dura | 10, solo torneo | no | 2,2 s | 100 % |

- **Sin copia, con la carga suave, el límite está entre 5 y 10 páginas por segundo.** Las páginas se refrescan cada 5 s: son entre 25 y 50 personas mirando llaves distintas. Si la caché de Vercel no absorbe nada, son 25 a 50
  personas mirando cualquier cosa.
- Los p95 de la carga suave salen de pocas muestras: en estas corridas, el p95 es el peor de 19 rounds y va de 0,43 a 0,79 s cuando no se satura.
- Las filas «Hoy» duras tienen 16 y 24 rounds y una sola carga del panel terminada por corrida.
- «Resumen y copia» lleva además la llave cargada con sus rounds en tres de sus cuatro corridas; sin copia y con la llave junta dio p95 de 0,36 y 0,35 s, igual que sin ella.
- La carga suave también es más pesada que una mesa real, que carga un round cada uno o dos minutos [S].
- Las p50 de «guardar» en Python van de 50 a 75 ms según la sección: cambian el round (abrir o cerrar un combate), la cantidad de mesas y si el resto de la máquina estaba ocupado.

## 15. Si el backend se muda: lenguaje y base

**[M]** Cuarto debate, todo en local. `prototipos/typescript/`, `rust_objeto/`, `python_worker/` y `wasm_python/`.

| Guardar un round, p50 | TypeScript | Rust | Python |
|---|---|---|---|
| Con Postgres a 2,4 ms | 27 y 31 ms | 23 y 26 ms (nativo) | 66 y 75 ms hoy; 22 con menos viajes; 130 a 144 en WebAssembly con `pg8000` |
| Con SQLite en un Durable Object, `workerd` directo | 1,3 y 1,4 ms | 1,4 y 1,4 ms | – |

- **Mismas respuestas.** TypeScript contra Python: 0 distintas en 263 y 301 pedidos de juego. TypeScript contra Rust en el objeto: 0 distintas en 195 lecturas y 705 pedidos.
- **Líneas.** En el objeto, 334 de TypeScript contra 484 de Rust más 319 de reglas (el Rust incluye además D1 y más reglas).
- **El olvido de un caso** lo marcan los dos compiladores. TypeScript dejó pasar dos `await` olvidados y una columna mal escrita; los cubren un `lint` y `kysely`.
- **Python en Workers: corrige lo dicho antes.** Este `app/` corrió en WebAssembly (Pyodide 314 en Node, **no en `workerd` ni en Cloudflare**): mismos bytes que en nativo, 472 de 507 pruebas pasan, 32 se saltan y 3 fallan (una por falta de hilos).
  Ocupa 75 MB sirviendo y pasa de 128 al reservar los 64 MiB que pide la contraseña del equipo. Gasta de 1,4 a 3,7 veces la CPU nativa: categorías, 20 ms contra 5.
- **Adaptarlo** toca 4 de los 73 archivos de `app/`, más las contraseñas y quizá el controlador de Postgres. `worker.py` es un boceto: enciende el vigilante de correos en cada pedido.
- **Un solo objeto para toda la federación** guarda con p95 de 20 a 54 ms hasta 40 páginas de hoy por segundo y cae a 0,6 a 1,2 s con 60. Python no puede leer esa base: el cambio es de una vez. La ida y la vuelta a Postgres se
  ensayaron: 4.934 filas, ninguna distinta.
- **Con Postgres se puede convivir:** dos celulares contra TypeScript y dos contra Python sobre el mismo round, 46 de 46 con un solo `201`.
- **D1 sin control de versión perdió ganadores** en 5 y 4 de 7 pares simultáneos. Con control, 0 de 7, con hasta siete reintentos.
- **argon2:** 0,45 s en JavaScript, 0,18 s de CPU en Rust, 0,08 nativo. No entra en los 10 ms del plan gratis de Workers.
- **Supabase, imitado con pgbouncer** (no es su pooler): en modo sesión pasan las 18 migraciones y 58 de 58 pruebas sin tocar el código. En modo transacción con psycopg de fábrica fallan 62 y 65 de 480 operaciones; con
  `prepare_threshold=None`, ninguna. Mudar la base: volcar 0,4 s y restaurar 0,7 s.
- **[S] Lo que nadie probó:** `SELECT … FOR UPDATE` a través del Hyperdrive real, la red entre Vercel, Workers y la base, y nada desplegado.
