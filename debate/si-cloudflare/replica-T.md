# Réplica T: TypeScript y Neon

**[M]** medido, **[L]** leído, **[C]** código, **[S]** supuesto. Guiones en `/tmp/t-4r/`.

## Contra Python

**«Solo 4 archivos»: casi cierto.** Corrí la app adaptada de P en WebAssembly: Pyodide 314 en Node, con SQLite y sin `psycopg`, `cryptography` ni argon2. Ocho rutas dieron los mismos bytes que en nativo.

| Mejor tiempo, 3 corridas [M] | Nativo | WebAssembly |
|---|---|---|
| Categorías con inscritos | 5 ms | **20 ms** |
| Una llave | 3,6 ms | 8 ms |
| Inscripciones | 76 ms | 161 ms |
| Memoria | – | 75 MB |
| Memoria con los 64 MiB que pide argon2 | – | **129 MB** |

- **La memoria pasa el tope de 128**, y faltan bibliotecas. P abandonaría con 110. Reservé esos 64 MiB a mano; no corrí argon2.
- **Su `worker.py` enciende el vigilante de correos en cada pedido.** El SDK de Cloudflare abre y cierra el `lifespan` en cada `fetch` (`start_application`) [C]. Usando esa función, cada pedido sumó de 1 a 3 consultas, y el primero, 16 a 18 [M]. Se arregla con una variable, pero sus pruebas no lo ven.

Es lo que menos reescribe, pero queda pegado al tope de memoria y conserva las consultas por fila.

## Contra Supabase

P lo concede: en Cloudflare no movería la base. En Render, su motivo es que `watch` agota Neon. Su propia tabla dice que, arreglando `watch`, Neon cuesta 0.

## Contra Rust

R dice que la rapidez no es su argumento. Le queda que un estado olvidado no compila; en TypeScript el compilador también marcó los tres lugares [M]. R abandonaría si TypeScript pasa la misma prueba con menos código: llevo 0 distintos en 263 y 301 pedidos, con unas 320 líneas [M]. Además, R no probó generar el OpenAPI, que es lo que Kike consume.

## Contra el objeto único

Su binario en `workerd` directo, con cuatro guardados por segundo:

| Páginas de hoy por segundo [M, 2 corridas] | p95 al guardar | CPU |
|---|---|---|
| 20 | 24 y 29 ms | 41 % |
| 40 | 20 y 54 ms | 75 % |
| 60 | **1.247 y 589 ms** | 100 % |

- Aguanta bastante y después cae de golpe. **Un torneo frena a otro**, porque comparten un hilo.
- **No se puede migrar por partes.** Python no lee esa base: hay que portar las 91 operaciones y cortar un día. Con Neon, Python y TypeScript escribieron a la vez y 46 de 46 rounds salieron bien [M].

## Lo que dicen contra lo mío

- **«Cambian 7.550 líneas»** (P). Es mi mayor costo. Se paga por rutas, con Python atendiendo el resto.
- **La distancia a la base** (R). Guardar tarda unos 30 ms contra 2. La mesa no lo nota frente a su propia red [S].
- Un pico de lecturas también cargaría a Neon. No lo medí.

## Concesiones

1. Python en WebAssembly gasta de 2 a 4 veces la CPU nativa: menos de lo que suponía.
2. Para mudarse ya, sin reescribir, elegiría Python.
3. El objeto es más simple y rápido al guardar que Neon.
4. Argon2 en TypeScript puro tarda 0,45 s; el de Rust gasta 0,18. Usaría ese módulo.
5. Neon gratis solo vuelve 6 horas atrás [L]. Con datos de menores hace falta Launch o una copia diaria.

## Postura final

- **Lenguaje:** TypeScript, por rutas, empezando por las lecturas públicas.
- **Base:** Neon, con Hyperdrive sin caché.
- **Supabase:** mudándonos, no. En Render, tampoco: arreglar `watch` y pagar Launch si hace falta. Solo por sus archivos o su panel.

## La prueba más barata

- **Lenguaje:** desplegar la app de P en un Worker, con datos inventados, y entrar diez veces como equipo. Si no pasa de 110 MB ni de tres veces la CPU nativa, gana Python.
- **Base:** dos celulares sobre el mismo round, 60 veces, por el Hyperdrive real contra una rama de Neon. Si `FOR UPDATE` falla una vez, gana el objeto.
- **Supabase:** arreglar `watch` y mirar una semana las CU-hora de Neon. Si aun así se acaban, comparar Launch y Pro.
