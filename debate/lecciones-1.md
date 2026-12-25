# Lo que la vuelta 2 recibe de la vuelta 1

Sin ganador: solo hechos nuevos, argumentos que se cayeron y preguntas abiertas. Los hechos están sumados en `hechos.md`, secciones 8 a 10.

## Argumentos que ya no sirven

- «El límite de 12 pedidos protege a la mesa.» Evita el atasco; la mesa sigue esperando detrás del público (p95 de 0,8 s al guardar un round, con 0,5 CPU).
- «Pagar Render Starter no toca código.» Con el vigilante de hoy, la base gratis se agota a mitad de mes.
- «Rust evitaría los errores que tuvimos.» Siete de 50, y una guardia de 30 líneas ve la mayoría de los bloqueos olvidados.
- «El SQL de Rust está comprobado al compilar.» El prototipo no usa esa función; hay que elegirla y mantener una base para compilar.
- «En Workers el público deja de estorbar a la mesa.» Nadie lo mostró: un isolate atiende muchos pedidos a la vez.
- «Rust es más rápido» y «Workers está más cerca» como razones solas. Con la base a unos milisegundos mandan los viajes, y quien llama es Vercel, no Bolivia.
- «Es mucho trabajo.» Las reglas no lo aceptan como razón suficiente.

## Preguntas sin responder

1. La página pública pide 58 llaves porque así está diseñada la lectura. ¿Conviene afinar esa lectura, o cambiar cómo se publican los resultados?
2. Hay tiempo y recursos. ¿Qué camino deja el mejor backend dentro de dos años, y no solo el próximo torneo?
3. ¿Cloudflare tiene que ser todo o nada?
4. ¿Qué pasa cuando el servidor se cae o se reinicia en pleno torneo? Nadie lo trató.
5. ¿Qué parte del sistema le duele de verdad a la mesa: la velocidad, la señal, o las reglas en duda de `docs/BACKLOG.md`?
6. ¿Qué evidencia barata, conseguida en una semana, haría cambiar de idea?
