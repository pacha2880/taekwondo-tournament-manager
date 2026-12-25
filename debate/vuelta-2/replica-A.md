# Réplica A: la foto sigue, pero corregida

Guiones en `/tmp/a-2r`; 0,5 CPU y base a 2,4 ms.

## 1. Ataques

### A B: lo que marca su compilador, Python también lo marca

Al agregar «expulsado», Rust señaló siete lugares y Python ninguno. Repetí la prueba [M]. Su `lib.rs` da siete errores. Traduje esos siete `match` a Python 3.10 con
uniones y `assert_never`: **pyright da siete errores, en las mismas decisiones**, podio incluido. B lo comparó con el código de hoy, que no usa esa técnica. Es una ventaja de diseño. A Rust le
queda la disciplina: olvidar un caso no compila; en Python hay que exigir pyright en CI.

En la mesa sin señal, su razón más fuerte, el núcleo es la parte fácil:

- `round_number` no alcanza para una cola. El reenvío del mismo round y otro celular con otros puntos reciben **el mismo `409`** [M]: la cola no sabe si su dato entró. Falta una clave por envío, que se hace en Python.
- La sesión es una cookie `httpOnly` que lee Vercel (`session.ts`) [C]. Sin señal no hay página ni permiso; eso se rediseña con cualquier lenguaje.
- Sus 453.000 acciones usan una base falsa (`repite.py`) [C]: prueban reglas, no bloqueos.

### A C: su ventaja real quizá ya está en Vercel

Su Worker con mi carga: cuatro mesas, 20 páginas, un pedido por página, dos corridas [M].

| p95 | Guardar | Página |
|---|---|---|
| Borde de C | 70 a 77 ms | 130 a 139 ms |
| Mi foto, corregida | 85 a 94 ms | 112 a 124 ms |

Su número aguanta y le gana al mío por unos 15 ms al guardar. Pero con Kike sin cambios los dos caen: 4,4 s por página la suya y 3,7 la mía (1 corrida). **Lo que arregla la página es pedir una sola cosa, no dónde se guarda.**

Queda la caída. C descarta Vercel mirando `use cache`, no su CDN, que admite [`stale-if-error`](https://vercel.com/docs/caching/cache-control-headers) en [todos los planes](https://vercel.com/docs/caching/cdn-cache) [L]: ante un `500` o un
fallo de red entrega la copia anterior. Con la foto en una ruta de Next, daría lo principal de C sin otro proveedor con datos de menores [S]. Pero la copia es regional y puede desalojarse [L]; su Durable Object es más firme.

## 2. Lo que dicen contra mí

- **«La versión vive en memoria» (B, sobre `/live`).** Cierto: con dos procesos, mi foto **no vio el cambio del otro en 4 s, 3 de 3** [M]. La corregí con `pg_current_snapshot()`, leído junto con la foto. Ahora lo ve en 0,5 a 0,7 s, 6 de 6,
  sin tocar el guardado [M]. Cuesta una consulta por segundo con público.
- **«El resumen gana en velocidad» (C).** Cierto. La foto cubre además llaves, podios y ranking.
- **«`load` guarda el error» (C).** Cierto: mi paso 5 no decía dónde conservar el dato bueno.

## 3. Concesiones

**Retiro** la versión en memoria, las «cero consultas» y la foto detrás de las rutas de hoy como mejora suficiente: con 20 páginas, guardar tarda 459 a 615 ms [M, 2 corridas].

**Adopto** de B los resultados como tipo cerrado y sus torneos al azar como prueba. De C, la edad visible de la foto, la lista cerrada de rutas y ensayar la caída.

## 4. Postura final

1. Starter, límite de pedidos y vigilante que duerme.
2. `publication` y su resumen, con versión de Postgres. Kike pide una vez.
3. Esa ruta, por la CDN de Vercel con `stale-if-error`. Si la prueba falla, entra el Worker de C, con **una** foto y no 60 rutas.
4. Reglas puras en Python con tipos cerrados.

B es peor como siguiente paso: no nombra un problema que exija Rust en el servidor. C es mejor que yo ante una caída larga, si Vercel no cumple.

## 5. La prueba más barata

- **A contra C, una tarde:** una vista previa de Vercel con `s-maxage=2, stale-if-error=86400` y un origen de juguete que se apaga una hora. Si la copia sigue saliendo, C sobra; si no, gana ese paso.
- **A contra B, preguntar a la mesa:** «¿Cuántas veces la señal te impidió guardar, y cuánto duró?». Si fueron minutos, B vuelve a competir.
