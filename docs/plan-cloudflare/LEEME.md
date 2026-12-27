# Plan: mudar el backend y la base a Cloudflare

27 de diciembre de 2026, contra `dev` en `62e3bbe`. Rama `plan/cloudflare`. Pacha decidió mudar **todo**, servidor y base, y dejar las
mejoras para después. Este es el plan de esa decisión: no vuelve a discutir si conviene. **No hay nada desplegado ni código de la mudanza.**

## La idea en seis líneas

1. El servidor se reescribe en **TypeScript con Hono** y corre en un Worker. Es un supuesto: se lo recomendamos y Pacha no eligió otro.
2. La base pasa de Neon a **un Durable Object con SQLite**: una sola base, dentro de Cloudflare, para toda la federación.
3. La API no cambia. **Para el cambio, Kike toca una sola cosa:** la dirección `API_URL`.
4. Python no puede leer la base nueva, así que no hay convivencia ruta por ruta: se porta todo aparte, se ensaya con copias de los datos y **se
   cambia una noche**.
5. Esa noche el sitio se sigue viendo; lo que se cierra un rato es **guardar**. No hace falta tocar `app/` para eso.
6. Hasta la primera escritura en Cloudflare, volver atrás es deshacer dos cambios. Después, un guion trae los datos de vuelta a Neon.

## Por qué un Durable Object y no D1

Los dos son SQLite de Cloudflare, con 10 GB por base y vuelta a cualquier minuto de los últimos 30 días.

- **D1 no puede leer, decidir y guardar de un tirón [L].** La app hace eso en 41 de sus 50 escrituras. Cuando dos mesas guardaron a la vez en D1 sin un
  control escrito a mano, **se perdió un ganador en 5 y 4 de 7 finales [M]**. Con el control, ninguno, pero hay que acordarse de ponerlo 41 veces.
- **En el Durable Object el problema no existe:** el código corre al lado de los datos, de a un pedido, y nadie entra en el medio. En las mismas
  pruebas, 0 de 7 perdidos y 40 de 40 rounds dobles bien **[M]**.
- **Uno solo y no uno por torneo.** Un atleta, su carnet y su cuenta cruzan torneos, y el ranking también. Partirlos obliga a mantener copias entre
  bases. Cloudflare desaconseja un objeto único porque no escala **[L]**; aquí la base pesa 0,5 MB con cinco torneos y el límite se mide antes del cambio (`R4`).
- **Lo que se pierde con cualquiera de los dos:** Postgres, sus herramientas y la salida fácil a Amazon ([`diseno.md`](diseno.md), «Salida a Amazon»).

## Lo que ya se probó, todo en local

- **El esquema entra.** Las 19 tablas, con sus claves, únicos y largos, creadas dentro de un Durable Object local.
- **La app de hoy funciona sobre esa base.** Las 406 pruebas de API y unidades y las 62 del simulador corrieron con el Python de hoy guardando en un Durable Object local, y **pasaron
  todas**. O sea que las consultas y las reglas caben en ese SQLite. Lo que falta es el servidor en TypeScript.
- **Los datos van y vuelven iguales.** Se mudó la base que dejó cada prueba, 355 bases y 101.365 filas, de Postgres a SQLite y de vuelta: ninguna fila distinta. Y una base con un torneo de 300 inscritos, 4.703 filas, pasó de Postgres al objeto y volvió en
  menos de un segundo, igual fila por fila, también con la base de destino cerrada.
- **Guardar se cierra sin tocar la app.** Una orden en Postgres deja la base en solo lectura: las páginas siguen en 200 y nada se escribe.
- **Se puede portar de a una ruta,** en el taller: un round lo guardó TypeScript y todo lo demás Python, los dos sobre el mismo objeto, y las pruebas pasaron. Fueron 64 de 64, con 212 rounds.
- **El mismo código corre fuera de Cloudflare.** Las mismas reglas y consultas jugaron 162 rounds en el objeto y en Node con un archivo SQLite:
  mismas respuestas y mismas tablas.

## Etapas

| # | Etapa | Qué queda al terminar | Se vuelve atrás con |
|---|---|---|---|
| 0 | Requisitos | copia de las bases de hoy, restaurada; la suite lista para juzgar al servidor nuevo; reglas congeladas | no cambia nada publicado |
| 1 | Cimientos | cuatro operaciones y la base nueva en Cloudflare, con datos inventados. **Se mide si el diseño aguanta** | borrar el Worker |
| 2 | Portar todo | las 91 operaciones en TypeScript, probadas; las vistas previas de Kike ya las usan | no cambia nada publicado |
| 3 | Ensayo general | el cambio practicado dos veces con copias de los datos, de ida y de vuelta, y un torneo de prueba jugado | borrar la copia |
| 4 | El cambio | una noche: el sitio lee y guarda en Cloudflare | `API_URL` a Render; si ya se guardó algo, el guion de vuelta |
| 5 | Guardia | Render y Neon quietos, de respaldo, hasta pasar un torneo real o un mes | el guion de vuelta |
| 6 | Cierre | sin Python, Render ni Neon | ya no: queda la copia |

Detalle, con cómo se comprueba y qué deja pasar a la siguiente: [`etapas.md`](etapas.md).

## Lo que cuesta

**5 USD al mes** por la cuenta de Cloudflare, con la base, las copias y los correos adentro. Después de la etapa 6, Render y Neon quedan en 0. El mes de un torneo depende de cuánta
gente mira, porque cada página de hoy hace 61 pedidos y se refresca cada 5 segundos. Sin contar lo que ahorre la caché de Vercel, que nadie midió:

| Un torneo de 10 horas | Ese mes |
|---|---|
| 500 personas, media hora cada una | unos 7 USD |
| 50 personas con la página abierta todo el día | unos 12 USD |
| 500 personas con la página abierta todo el día, el peor caso | unos 110 USD |

El plan gratis no alcanza: da 10 ms de cálculo por pedido y revisar una contraseña del equipo necesita unos 300 **[M]**. Cuentas en [`diseno.md`](diseno.md), «Costos».

## Lo que tiene que decidir Pacha

| | Decisión | Recomendación | Qué cambia según la respuesta |
|---|---|---|---|
| 1 | ¿Cuándo es el próximo torneo real? | que el cambio quede a más de dos semanas, antes o después | si cae antes de terminar la etapa 3, ese torneo se juega con Python, como hoy |
| 2 | ¿Hay datos reales en `dev`, que es lo que muestra hoy el sitio? ¿Y en producción? | mirar los conteos de `Q3` y decirlo | si solo hay en `dev`, se muda esa. Si solo hay en producción, se muda esa **y lo que hoy muestra el sitio desaparece**. Si no hay en ninguna, se empieza vacío y es más simple. Si hay en las dos, se suma una tarea grande para juntarlas (`C1`) |
| 3 | ¿Se congelan las reglas de `dev` desde la etapa 2? | **sí:** sin funciones nuevas hasta el cambio; un arreglo urgente va en los dos lenguajes | si no, cada función se escribe dos veces |
| 4 | ¿Quién guarda la clave de las copias? | Pacha, fuera del repo y de Cloudflare. Hay datos de menores | sin esa clave las copias no se abren |
| 5 | ¿Dirección propia para la API? | sí, si tiene dominio | sin ella sirve la de `workers.dev`, pero una mudanza futura vuelve a tocar el sitio de Kike |

**Lo que hay que darnos para empezar:** nada para la etapa 0, salvo correr dos guiones en su PC. Para la 1: el plan Workers Paid activo, un permiso para publicar y cuatro valores inventados para el ambiente de pruebas
([`piezas.md`](piezas.md), «Lo que se le pide a cada persona»). Los secretos los pone Pacha en los paneles, nunca en un chat.

## Sin comprobar

**Nada corrió en Cloudflare.** Cada duda tiene su prueba en [`riesgos.md`](riesgos.md). Las que más pesan:

- cuánto tarda un pedido con la red de verdad, y dónde queda ubicado el objeto;
- cuánta gente aguanta un solo objeto: en local, 40 páginas de hoy por segundo sí y 60 no **[M]**. Son unas 200 personas refrescando cada 5 s si
  Vercel no reutiliza nada; el Render de hoy no llega a 10. Si no llega a 500, se suma una memoria de un segundo
  antes del cambio, y se le dice a Pacha el tope medido (`R4`);
- cuánto trabajo es portar las 91 operaciones: hay cuatro de prueba, hechas en el debate;
- las contraseñas en la memoria de un Worker de verdad.

## Qué leer

| Quién | Qué |
|---|---|
| Pacha | este archivo y [`etapas.md`](etapas.md) |
| Quien tome una tarea | [`piezas.md`](piezas.md), después [`diseno.md`](diseno.md) entero |
| Quien dude de que las respuestas son iguales | [`igualdad.md`](igualdad.md) |
| Quien busque una ruta | [`inventario.md`](inventario.md): las 91 operaciones, su grupo, su juez y si Kike la usa |
| Quien quiera repetir una prueba | [`pruebas/LEEME.md`](pruebas/LEEME.md) |

En estos archivos, **[M]** es medido aquí en local, **[L]** leído en la fuente enlazada, **[C]** visto en el código y **[S]** supuesto. El debate que
precede a este plan está en la rama `debate/futuro-backend`; la versión anterior, con la base en Neon, en el commit `5cac469`.
