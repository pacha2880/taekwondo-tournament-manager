# Lo que la vuelta 3 recibe de las anteriores

Sin ganador: hechos, argumentos caídos y preguntas. Los hechos están en `hechos.md`; los nuevos, en las secciones 11 a 13. Los argumentos caídos en `lecciones-1.md` siguen caídos.

## Argumentos que ya no sirven

- «Solo el compilador de Rust avisa de un caso olvidado.» Python con uniones, `assert_never` y mypy o pyright marcó los mismos 7 lugares. Tres agentes lo comprobaron por separado.
- «Hace falta Cloudflare para aguantar al público.» Una foto en memoria en Python sirvió 300 páginas por segundo con 0,5 CPU sin frenar a la mesa.
- «Con un resumen en SQL alcanza siempre.» Alcanza si pocas páginas por segundo llegan a Python. Con los tres pedidos y 40 por segundo, se hunde.
- «500 personas no son más carga.» No está asegurado: depende de una caché de Vercel que nadie midió.
- «La versión en la memoria del proceso basta.» No, apenas hay dos procesos; y Render solapa dos en cada despliegue.
- «`round_number` alcanza para una cola sin señal.» No distingue un reenvío propio de otro celular.
- «Si el servidor cae, el público sigue viendo.» Eso ayuda al público, no a la mesa, que igual no guarda.

## Preguntas sin responder

1. Todos los arreglos imitables en Python ganaron por baratos. ¿Hay algún diseño que valga la pena y que Python en Render **no** pueda copiar?
2. Portar una ruta de escritura con sus reglas llevó una sesión de un agente, con cero diferencias en el juego. Si reescribir ya casi no cuesta, ¿qué queda en contra de hacerlo todo ahora?
3. Hoy cada escritura bloquea la fila del torneo en Postgres: en la práctica, un torneo tiene un solo escritor a la vez. ¿Qué diseño aprovecha eso?
4. ¿Cuándo se para de optimizar, y en qué conviene gastar los recursos que sobran?
5. ¿Qué cambio chico de Kike vale más que cualquier cambio del backend?
