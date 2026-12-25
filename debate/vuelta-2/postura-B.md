# Postura B: las reglas en Rust primero, el servidor después

## Tesis

En dos años lo caro será cambiar reglas sin romper medallas mientras muchos agentes tocan el código [S]. Conviene un núcleo de reglas puro en Rust, sin base ni red, que corra
igual en el servidor y en el celular de la mesa.

No defiendo Rust por memoria: el proceso pesa 6 MB contra 97 [M], pero el plan más chico de Render ya da 512 [L]. Tampoco por el guardado: baja de 68–73 a 23 ms de p50 [M]
(0,5 CPU, base a 2,4 ms), pero por hacer menos viajes, y Python también puede.

## Lo que medí

Migré `POST /matches/{id}/rounds`: token del equipo, rol, bloqueo, avance y `422`. El núcleo cubre además retiro, deshacer, llamado, inspección, corrección y medallas de llave. Son 319 líneas de
núcleo y 320 de servidor.

- **Reglas [M].** Las funciones reales de Python contra Rust: todas las llaves de 2 y 4 con seis desenlaces por combate, más 23.400 torneos al azar de 4, 8 y 16. En 453.000 acciones, cero diferencias.
- **¿La comparación ve errores? [M]** De ocho metidos a propósito, uno no compiló, seis salieron enseguida y uno solo al dirigir el azar.
- **HTTP [M].** 263 pedidos de juego: mismas respuestas byte a byte y mismas filas (de la hora de fin, solo si existe). En formato y permisos, 93 de 284 salieron distintos; entre ellos, Rust aceptaba un token con fecha futura. Tras una pasada
  quedan 36 de 309: 35 son JSON roto o `NaN`, y uno es un `500` que Python da hoy (cuerpo que no es UTF-8, sin `Content-Type`).
- **Estado nuevo [M].** Agregué «expulsado» a los estados del combate. Rust marcó siete lugares por decidir, entre ellos el podio. En Python pasaron las 475 pruebas, y mypy y pyright dieron los mismos errores que antes.
  Como **motivo** de victoria, en cambio, Rust marcó un solo lugar, y no era el podio. Python con `assert_never` lograría parte de esto [S].
- **SQL [M].** Con `sqlx::query!`, renombrar una columna en la base rompe la compilación.
- **Celular [M].** En WebAssembly el núcleo pesa 64 KB (24 comprimido) y repitió 16.800 torneos en Node sin diferencias.

## Plan, en orden

1. **Congelar la regla.** Se porta lo de hoy, dudas incluidas; los cambios de `docs/BACKLOG.md` entran después.
2. **Python es el oráculo.** Comparación, errores a propósito y la tabla de `tests/test_podium_rules.py` corren en cada PR. Una diferencia bloquea el merge.
3. **Sombra.** Python responde; el núcleo, con PyO3 (no lo probé), recalcula podio y avance y anota diferencias. Un torneo real entero en cero.
4. **El núcleo decide dentro de FastAPI.** El código viejo queda como oráculo en las pruebas.
5. **Servidor en axum, entero, sobre las mismas tablas.** No por partes en las escrituras: cuando Rust cerró un combate, el `/live` de Python no se enteró [M], porque su versión vive en memoria
   (`live_board.py`). El cambio se hace entre torneos. Volver atrás es cambiar la dirección: los dos escribieron la misma base en 80 carreras, con un solo guardado cada vez [M].
6. **Mesa sin señal,** con Kike: el celular aplica la regla, guarda en cola y reenvía. `round_number` ya rechaza repetidos [C].

Los pasos 1 a 4 valen aunque el 5 nunca se haga.

## Qué gana cada persona

- **Mesa:** con el paso 6, seguir cargando y ver quién pasa aunque se corte. Antes, nada.
- **Público:** casi nada.
- **Kike:** el mismo OpenAPI y un módulo que avanza la llave igual que el servidor.
- **Abel:** podios comprobados contra dos implementaciones.
- **Pacha:** un lenguaje cercano a C++ y un compilador que señala lo olvidado.
- **Reinicio en pleno torneo:** el proceso responde en 0,01–0,03 s contra 1,7 con 0,5 CPU [M], sin contar migraciones ni a Render.

## Riesgos

- **Dos lenguajes** durante meses: cada regla se escribe dos veces.
- **El `422` pesa:** `input.rs` son 106 líneas para tres enteros; pydantic hoy lo regala.
- **El sorteo** no se compara igual a igual sin copiar el azar de Python; quedan sus propiedades.
- **Sin portar:** poomsae, Festival, ranking y el token de Firebase.

## Qué no resuelve

La página de 58 llaves, el plan que duerme, el vigilante que agota Neon ni las reglas en duda. Eso va antes y en Python.

## Qué me haría abandonarla

- Que la mesa diga que la señal nunca le impidió cargar. Sin el paso 6, el núcleo compite con unas funciones puras en Python con `assert_never`, y ahí mi ventaja es chica.
- Una sola diferencia de medallas en la sombra que nadie sepa explicar.
- Para el paso 5: que tras el 4 nadie pueda nombrar un problema que el servidor nuevo resuelva. Hoy yo no lo tengo probado.
