# Acta de la vuelta 2

Escribe quien coordina, después de leer posturas y réplicas.

## Las tres posturas

- **A, publicar una foto:** Python en Render, pero el público deja de leer el modelo de escritura. Una foto por torneo ya armada, con ETag.
- **B, núcleo de reglas en Rust:** puro, sin base ni red, igual en el servidor y en el celular de la mesa. El servidor en Rust, después y solo si hace falta.
- **C, Cloudflare solo por delante:** un Worker con un Durable Object guarda la última foto y la renueva cuando la API avisa. Las escrituras siguen en Render.

## Los ataques que cambiaron algo

| Quién a quién | Ataque | Qué pasó |
|---|---|---|
| B a sí misma | Escribió el mismo núcleo en Python: 335 líneas contra 319, cero diferencias, y los **mismos 7 avisos** del verificador de tipos al agregar un estado | Retiró Rust y se quedó con el núcleo puro en Python |
| A y C a B | Cada una, por su lado, tradujo los siete `match` a Python con `assert_never`: 7 de 7 | Confirmado tres veces, por separado |
| C a sí misma | Mandó 300 páginas por segundo a la foto en Python: p95 al guardar de 74 a 106 ms con un tercio de la CPU | Retiró Cloudflare como plan; queda de respaldo ante caídas |
| C a A | El resumen con sus tres pedidos se hunde a 40 páginas por segundo (4,5 a 5,6 s al guardar) | «Con el resumen basta» deja de ser cierto si Vercel no comparte su caché |
| A a sí misma | Con dos procesos, su foto no veía el cambio del otro en 4 s, 3 de 3 | La corrigió con una versión leída de Postgres: 0,5 a 0,7 s |
| B a A | La foto sirve 2 de los 129 pedidos de la página de pesaje | «Cubre todas las páginas» se cayó |
| A a C | La CDN de Vercel ya ofrece `stale-if-error` en todos los planes | Quita la razón principal de C, si se prueba que aguanta |
| A a B | Para una cola sin señal, un reenvío y otro celular reciben el mismo `409`: falta una clave por envío | Aceptado |

## Cómo terminó cada una

- **A:** Python en Render; una foto pública que Kike pide una vez, a través de la CDN de Vercel; Cloudflare solo si esa CDN falla.
- **B:** abandonó Rust. Resumen en SQL, último dato bueno en el sitio, que el formulario de la mesa no pierda el round, y después el núcleo puro en Python antes de tocar las medallas en duda.
- **C:** abandonó Cloudflare como plan. La base es la foto de A; el borde, un respaldo.

## Por qué cambiaron

La vuelta 1 terminó con las posturas corregidas; en esta, dos de tres **dejaron su camino** porque construyeron la alternativa barata y empató. Lo que las movió no fue un argumento sino un prototipo ajeno hecho con las propias manos.

## Lo que quedó flojo

- Rust y Cloudflare perdieron contra «lo mismo, en Python». Nadie probó un diseño que Python en Render **no pueda** copiar. Hay uno sin mirar: un Durable Object por torneo como único escritor, que haría innecesarios los bloqueos.
- Tampoco se atacó de frente la premisa de Pacha: si el costo de reescribir casi desapareció (B portó una ruta de escritura con sus reglas dentro de una sola sesión), ¿por qué no reescribir todo ahora?
- A y B siguen sin decir cuándo **parar** de optimizar.
