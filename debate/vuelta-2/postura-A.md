# Postura A: publicar los resultados una vez por cambio

## Tesis

El público lee el modelo de escritura llave por llave: 58 pedidos por página [M, hechos 2]. Propongo seguir en Python sobre Render y separar la lectura. Cada torneo tiene una **foto pública** ya armada
(torneo, categorías, llaves, podios, ranking) con ETag. El gasto en la base depende de los cambios, no de cuántos miran.

**Forma:** en memoria, extendiendo `app/services/live_board.py`. Se arma cuando alguien la pide, a lo sumo una vez por segundo.

- **No una tabla:** armarla al guardar sumaría unos 100 ms a un guardado de 58, con el torneo bloqueado [M las partes, S la suma].
- **No un archivo en R2:** serían nombres de menores en otro servicio, que hay que borrar y reintentar.
- **No solo un resumen en SQL:** deja afuera llave, podios y ranking.

## Lo que medí

Prototipo en `/tmp/a-2` (`foto.py`, `mesa.py` copiado). 63 rutas públicas dan el mismo JSON que hoy, salvo el orden de los combates. 0,5 CPU, base a 2,4 ms, cuatro mesas que guardan cada segundo y
leen su llave, p95 en ms [M]:

| Servidor (corridas) | Páginas | Guardar | Leer la mesa | Página |
|---|---|---|---|---|
| Nadie mirando (1) | 0 | 70 | 69 | |
| Límite de 12 (1) | 4 | **3.105** | 2.714 | 5.102 |
| Límite de 3 y fila aparte (2) | 4 | 316 a 318 | **2.811 a 2.945** | 4.160 a 4.480 |
| Foto, Kike sin cambios (2) | 4 | 162 a 166 | 75 a 77 | 361 a 366 |
| Foto, Kike sin cambios (1) | 20 | **459** | 448 | 3.266 |
| Foto, un pedido (2) | 4 | 105 a 116 | 72 a 73 | 214 a 228 |
| Foto, un pedido (2) | 20 | 86 a 88 | 78 a 82 | 99 a 119 |
| Resumen SQL (1) | 4 | 73 | 69 | 73 |
| Resumen SQL (2) | 20 | 86 a 102 | 80 a 94 | 74 a 92 |

- Con el límite de 3, lo que la mesa **lee** espera casi 3 s.
- Armar la foto cuesta 37 a 40 ms de CPU. Sin cambios, 200 pedidos con ETag hicieron **cero consultas**.
- **El resumen le gana a la foto con 4 páginas y empata con 20.** La foto no gana por velocidad: gana por cubrir todas las páginas con un diseño.
- Con 20 páginas y Kike sin cambios vuelve la espera. El servidor usó 39 % de su límite, así que parte puede ser del cliente de prueba [S].
- Con 0,1 CPU tampoco alcanza: guardar da p95 de 2,2 s (1 corrida).

## Plan en orden

1. **Render Starter** (7 USD [L]), límite de 12 para las demás rutas y publicar 0.11 a 0.14.
2. **Vigilante:** `watch` duerme hasta el próximo cierre o reintento y recalcula tras cada commit. Neon puede dormir aunque haya público.
3. **Foto detrás de las rutas de hoy, solo sin token.** El simulador compara foto y lectura directa tras cada acción.
4. **`GET /tournaments/{id}/publication`** y su resumen. Kike cambia `fetchCategoryStats`, después `fetchLiveStats`, y al final llave y ranking.
5. **Última foto buena:** hoy un fallo reemplaza el dato en `public.ts` [C]. Kike conserva el último bueno.
6. **`/live` sale de la misma foto.** SSE queda para la pantalla del local.

## Si el servidor se reinicia

Todo se rehace desde Postgres. Maté el proceso: la foto volvió en 2,3 a 2,4 s y el ETag anterior siguió valiendo (3 de 3, 0,5 CPU, sin alembic ni Render) [M]. En ese hueco la mesa no guarda, y el público
ve resultados recién con el paso 5. Render lista `stale-if-error` en su [caché de borde paga](https://render.com/docs/web-service-caching) [L]: falta probarlo.

## Qué gana cada uno

- **Mesa:** guarda y lee casi como si nadie mirara (paso 4).
- **Público:** página en décimas, y resultados aunque caiga el servidor (paso 5).
- **Kike:** una llamada en lugar de 58, sin apuro.
- **Abel:** un torneo que no se frena con público.
- **Pacha:** un solo lugar dice qué es público, con prueba automática.

## Dentro de dos años

La foto es JSON con versión: puede servirla Render, un borde o Workers sin mover las reglas de escritura. El límite es un solo proceso [C, `docs/DECISIONS.md`]. Con dos, la versión pasa a la base.

## Riesgos

- `weigh_in` cambia por reloj, sin commit [C]: la foto tiene que vencer en `registration_deadline`.
- Un deploy [solapa dos procesos](https://render.com/docs/deploys) unos 60 s [L]; un SSE en el viejo no vería cambios [S]. El día del torneo no se despliega.
- La caché de Next [«normalmente no persiste»](https://nextjs.org/docs/app/api-reference/directives/use-cache) entre pedidos en serverless [L]: puede haber más pedidos que los previstos.

## Qué no resuelve

Los 58 ms del guardado; la mala señal; las 325 consultas de `/registrations`; el admin, que sigue pidiendo llave por llave; las reglas en duda de `docs/BACKLOG.md`.

## Qué me haría abandonarla

- Una semana de registros muestra que casi todos usan una página: basta el resumen.
- Armarla en Render pasa de 300 ms.
- Hace falta más de un proceso antes de un año.
