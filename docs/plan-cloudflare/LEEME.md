# Plan: mudar el backend de Render a Cloudflare

26 de diciembre de 2026, contra `dev` en `62e3bbe`. Rama `plan/cloudflare`. **Es un plan: no hay nada desplegado ni código de la
mudanza en `app/`.** Sale del debate de la rama `debate/futuro-backend`, comprobado de nuevo contra el código y la documentación de hoy.

## La idea en cinco líneas

1. El backend se reescribe en **TypeScript con Hono**, y la base **sigue siendo la misma en Neon**.
2. Delante de Render se pone un Worker, **la puerta**: contesta lo que ya está en TypeScript y pasa el resto a Python.
3. Kike cambia **una variable** en Vercel, `API_URL`: primero en sus vistas previas y después en el sitio publicado.
4. La convivencia por partes ocurre **solo en el backend `dev`**. El de producción cambia una vez, con todo ya portado.
5. **La suite de hoy es el juez.** Ya se probó: corre contra un servidor de afuera y ve lo mismo que por dentro.

**Ojo:** el sitio publicado de Kike lee hoy del backend **`dev`**, no del de producción
([su README](https://github.com/ArtesanoWeb/taekwondo-tournament-web#despliegue)). O sea que lo que se prenda en `dev` lo ve el público. Por eso
cada paso se prende antes en una puerta aparte, la de las vistas previas, y la etapa 7 muda también los datos, no solo el servidor.

## Etapas

| # | Etapa | Qué queda al terminar | Se vuelve atrás con |
|---|---|---|---|
| 0 | Preparar | en Python: el resumen por torneo, que ya quita la lentitud; copia diaria de la base; la suite lista para juzgar; 0.14.0 publicada | revertir el PR; lo publicado, con la copia del día |
| 1 | Piloto | 3 rutas portadas en Cloudflare, con datos inventados. **Aquí se decide si se sigue** | borrar el Worker |
| 2 | La puerta en `dev` | todo `dev` pasa por Cloudflare; Python contesta casi todo | `API_URL` a Render |
| 3 | Lecturas públicas | lo que ve el público sale de TypeScript, `/live` incluido | una variable, por ruta |
| 4 | La mesa | rounds, retiros, cola, inspección, pesaje, poomsae, premiación | una variable, por ruta |
| 5 | Administración | atletas, inscripciones, torneos, estructura y sorteo | una variable, por ruta |
| 6 | Identidad y correos | logins, cuentas de Firebase, bandeja y vigilante | una variable, por ruta |
| 7 | Producción | el sitio usa el backend y los datos de producción, en Cloudflare; Render queda de respaldo | `API_URL` al Render de producción |
| 8 | Apagar Render | sin Python; el mismo código probado como contenedor, listo para Amazon | el contenedor de TypeScript |

Detalle de cada una, con cómo se comprueba y qué condición deja pasar: [`etapas.md`](etapas.md).

## Lo que preguntó Pacha

- **¿Deploys más rápidos?** Sí en la publicación: segundos contra construir una imagen Docker. Lo que manda es el CI, que hoy corre la
  suite en fila; el plan la parte en seis y la corre en paralelo. En local, 398 pruebas en seis partes tardaron menos de un minuto.
- **¿Escala?** El servidor deja de ser el límite; pasa a serlo la base. Por eso el resumen por torneo y las consultas juntas entran en
  el plan y no después.
- **¿Se puede llevar a Amazon?** Sí, y se prueba en cada PR: el mismo código corre como Worker y como servidor Node. En local, 61 de 61
  pruebas pasaron en los dos. Detalle en [`diseno.md`](diseno.md), «Salida a Amazon».

## Decisiones que son de Pacha

| | Decisión | Recomendación |
|---|---|---|
| 1 | ¿Se hacen las etapas 0 y 1? | **Sí.** La 0 sirve aunque no haya mudanza, y la 1 contesta la duda grande sin tocar lo que usa Kike. Lo demás se decide con el resultado |
| 2 | ¿Hay un torneo real pronto? ¿Qué día? | Ninguna etapa se abre a menos de dos semanas de un torneo. Si hay uno en menos de un mes, solo la etapa 0 |
| 3 | ¿Se congelan las reglas nuevas? | **Por grupo:** lo ya portado no recibe funciones nuevas hasta después de la etapa 7. Un arreglo va en los dos lenguajes, para que volver atrás no lo pierda |
| 4 | ¿Se publica la 0.14.0 con Python antes de la etapa 2? | **Sí.** Producción está en 0.10.0 y `main` va muy atrás: así hay de dónde sacar un arreglo urgente, y el día del cambio se cambia una sola cosa |
| 5 | ¿Dirección propia para la API (`api.` más un dominio suyo)? | **Sí, si tiene dominio.** Con ella, ir a Amazon después no le cambia nada a Kike. Si no, sirve la de `workers.dev` |
| 6 | ¿Con qué datos se juega el torneo: los de producción o los de `dev`? | **Los de producción.** `dev` se borra y se siembra. Pero hoy el sitio publicado muestra los de `dev`. **Conviene saber ya si algo de ahí es real:** pasarlo es una tarea aparte (`C2`) y necesita su copia desde ahora |
| 7 | Workers Paid, 5 USD al mes por cuenta | **Sí, desde el piloto.** El gratis da 10 ms de CPU por pedido y una contraseña necesita unos 80. Quizá ya lo pague por otro proyecto |
| 8 | ¿Se separa `dev` en su propio proyecto de Neon? | **Sí, antes de la etapa 2.** Hoy es una rama, y las 100 CU-horas gratis se cuentan por proyecto: `dev` puede dejar sin base a producción **[L]** ([Neon](https://neon.com/docs/introduction/plans)) |
| 9 | ¿Quién guarda la clave de las copias? | **Pacha,** fuera del repo, que es público, y de Cloudflare. Hay datos de menores |

Las cuatro dudas marcadas **A** en `docs/BACKLOG.md` no bloquean la mudanza, pero conviene cerrarlas antes de la etapa 4: después se
cambian en TypeScript.

## Sin comprobar

**Nada corrió en Cloudflare, Neon ni Render.** Lo que más pesa, con la prueba que lo resuelve en [`riesgos.md`](riesgos.md):

- que `SELECT … FOR UPDATE` funcione por el Hyperdrive real: su documentación no lo nombra;
- que un pedido cortado a la mitad suelte el bloqueo;
- que Hyperdrive deje dormir a Neon; si no, el plan gratis no alcanza;
- cuánto cuesta portar las 91 operaciones: hay una portada, cargar un round, y la consulta de otra;
- que las contraseñas entren en la memoria de un Worker de verdad.

## Qué leer

| Quién | Qué |
|---|---|
| Pacha | este archivo y [`etapas.md`](etapas.md) |
| Quien tome una tarea | [`piezas.md`](piezas.md), después [`diseno.md`](diseno.md) entero |
| Quien dude de que las respuestas son iguales | [`igualdad.md`](igualdad.md) |
| Quien busque una ruta | [`inventario.md`](inventario.md): las 91 operaciones, su grupo, su juez y si Kike la usa |
| Quien quiera repetir una prueba | [`pruebas/LEEME.md`](pruebas/LEEME.md) |

En estos archivos, **[M]** es medido aquí en local, **[L]** leído en la fuente enlazada, **[C]** visto en el código y **[S]** supuesto.

## Qué cambia respecto del debate

- **No hace falta un Durable Object para `/live`.** El debate lo daba por hecho. Alcanza con rehacer la foto a lo sumo una vez por segundo
  (`diseno.md`, «Pantalla en vivo»), y así no queda nada que ate a Cloudflare.
- **El resumen por torneo va primero en Python,** no como primera ruta de TypeScript. Son unas 35 líneas, la mejora llega ya, y sin él en Python
  volver atrás rompería las páginas de Kike que lo usen.
- **Producción no convive por partes.** Se había propuesto migrar por partes con Render atendiendo el resto; en `dev` sí, en producción
  sumaría dos sistemas el día del torneo a cambio de nada.
- **La suite sirve de juez más de lo que se creía:** 391 de 398 pruebas pasan contra un servidor de afuera, y las 7 que no, tocan piezas
  internas **[M]**.
- **El sorteo sí se puede comparar exacto,** grabando los números al azar: 20.000 sorteos, ninguno distinto **[M]**.
- **La contraseña del equipo deja de ser un problema** si antes se baja su costo de 64 a 19 MiB: 79 ms en `workerd` contra 307 **[M]**.
- **Cambió afuera:** Hono va por la 5, Cloudflare recomienda `cf` en lugar de `wrangler`
  ([aviso](https://developers.cloudflare.com/cf/wrangler/)) y cobra los registros por GB desde el 1 de diciembre
  ([precios](https://developers.cloudflare.com/observability/pricing/)), y App Runner de Amazon ya no acepta clientes nuevos
  ([aviso](https://docs.aws.amazon.com/ja_jp/apprunner/latest/dg/apprunner-availability-change.html)).
