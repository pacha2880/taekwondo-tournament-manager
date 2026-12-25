# Postura B: migrar a Rust, por partes y con Python como oráculo

**Tesis.** Conviene terminar con un binario de Rust (axum + sqlx) en Render Starter. La razón principal no es la velocidad: es que el compilador revise los bloqueos y el SQL de un código que cambian agentes a este ritmo.

**[M]** medido, **[L]** leído, **[S]** supuesto. Lo que no cita archivo sale de `hechos.md` o `plataformas.md`.

## Por qué Rust

- **Bloqueos.** «Primero el torneo, después la fila, y releerla» es una convención: hay 24 llamadas a `lock_tournament_or_404` y `lock_and_reread_or_404` (`app/services/access.py`) y el lenguaje no impide olvidar una [L]. En Rust, las funciones que escriben exigirían un `TorneoBloqueado` que solo se obtiene con `SELECT … FOR UPDATE`; olvidarlo no compilaría.
- **SQL visible.** Sin carga perezosa, un N+1 hay que escribirlo. Sobrarían funciones como `_write_weigh_in_statuses_the_draw_reads` (`tournaments.py`), que ordenan el estado oculto de la sesión [L]. `sqlx` puede comprobar las consultas contra una base al compilar [L, su README]; el prototipo aún no lo usa.
- **Margen.** Las 58 llaves juntas tardaron 0,09 a 0,13 s, sin errores, incluso con 0,1 CPU, y gastaron unos 13 ms de CPU en total [M: tres ráfagas por nivel, base local, prototipo]. Kike no cambiaría ninguna llamada.
- **Arranque.** Hasta la primera respuesta con datos pasaron 0,01 a 0,04 s, con 13 MB de memoria [M: prototipo de tres rutas, sin migraciones]. Hoy la app suma 15,8 s con 0,1 CPU [M].

## Dónde

Render Starter: no duerme, conserva la URL y tiene una sola instancia, así que `/live` sigue en memoria. En Workers, `sqlx` normal no compila [M] y `/live` necesitaría un Durable Object.

## Plan

1. **Arreglar Python primero:** limitar los pedidos en vuelo y publicar lo pendiente.
2. **Hacer portátil el oráculo.** El `client` de `tests/conftest.py` pasa a hablar HTTP con un proceso, sobre Postgres. Solo 5 de los 52 `tests/test_*.py` no tocan `app`, la sesión, el reloj ni parches [M, búsqueda de texto]. El reloj, la semilla y las claves falsas de Firebase van en una opción de compilación ausente en producción.
3. **Poner Rust delante, en el mismo contenedor.** Atiende las rutas migradas y reenvía el resto a Python. Una variable decide el destino de cada ruta.
4. **Migrar las lecturas.** En `dev`, cada `GET` se ejecuta en los dos y se compara. Se registran solo la ruta y el campo que difiere, porque hay datos de menores.
5. **Migrar `/live` antes de la primera escritura.** Su versión sube dentro del proceso de Python (`_bump_version`, `live_board.py`), que no vería lo que escriba Rust. Como toda escritura HTTP pasaría por Rust, él la subiría.
6. **Migrar las escrituras por grupo:** pesaje, combates, inscripción, torneo. Los dos lenguajes pueden convivir porque los bloqueos de negocio están en filas de Postgres [L]. Las ráfagas de `tests/chaos` se corren también mezclándolos.
7. **Retirar Python** después de un torneo real completo sin diferencias. Hasta entonces, Alembic manda sobre el esquema.

**Contrato y textos.** El OpenAPI de hoy (232 KB, 86 esquemas, 91 operaciones [M]) se congela y Rust lo sirve tal cual. Después lo genera `utoipa`, y CI exige diferencia cero. Los mismos cuerpos, válidos e inválidos, van a los dos servidores y se comparan los textos.

**Vuelta atrás.** Cambiar la variable y reiniciar devuelve la ruta a Python, porque las migraciones solo agregan y ambos usan las mismas tablas.

## Qué gana cada uno

- **Mesa de control:** menos errores de concurrencia. Cargar un round no se sentirá mucho más rápido [S].
- **Público:** margen de CPU en el pico.
- **Kike:** nada nuevo.
- **Abel:** estabilidad, por los mismos 7 USD.
- **Pacha:** errores al compilar y no en el torneo. Su C++ ayuda.

## Riesgos

- **Los `422` son lo más difícil.** Pydantic acepta `"7"` como entero en `RoundScoreCreate` [M]; `serde` no lo hace por defecto. El frontend lee `loc` (`src/lib/api/errors.ts`) [L].
- Durante la convivencia, cada función nueva costaría más [S].
- Rust también puede agotar el pool si un pedido retiene una conexión y pide otra.
- El compilador no detecta una medalla mal asignada.

## Qué no resuelve

No acerca Neon ni evita que duerma. El atasco actual se arregla igual con un límite en Python. **Con 0,5 CPU y ese límite, Python ya sirve la página en 1,0 s [M]: solo por velocidad, hoy no migraría.**

## Qué me haría abandonarla

- Que casi ninguno de los errores ya corregidos en el repo fuera de bloqueo, consulta o estado oculto. No lo comprobé.
- Que el piloto (oráculo, lecturas y pesaje) no llegue a diferencia cero en los `422`.
- Que una prueba estática en Python vigile los bloqueos igual de bien.
- Que Abel necesite funciones nuevas más rápido de lo que permite mantener dos lenguajes.
