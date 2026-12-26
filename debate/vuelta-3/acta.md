# Acta de la vuelta 3

Escribe quien coordina, después de leer posturas y réplicas.

## Las tres posturas

- **A, el mínimo que cumple, y parar:** Python en Render, una copia corta de cada respuesta pública (68 líneas) y tres cambios chicos.
- **B, reescribir todo en Rust ahora:** porque reescribir ya casi no cuesta. Portó poomsae, podios y ranking con Festival en 27 minutos y pasó 506 de 507 pruebas.
- **C, un Durable Object por torneo:** el único diseño que Python en Render no puede copiar tal cual. El objeto es dueño del torneo solo entre `start` y `finish`.

## Los ataques que cambiaron algo

| Quién a quién | Ataque | Qué pasó |
|---|---|---|
| Las tres a A | **El panel del admin pide 58 llaves con token y no pasa por la copia.** Abrirlo cada 5 a 10 s lleva el p95 al guardar de 65 a entre 742 y 936 ms | Aceptado. El resumen deja de ser opcional, y Kike tiene que usarlo también en el admin |
| B, C y A misma a A | La mesa y el acta piden el podio **sin token**: con la copia, tras la final se veía el podio sin campeón (12 de 12, 9 de 9, 6 de 6) | Corregido: podios y ranking valen solo si nadie escribió |
| A a sí misma | Midió guardar **y volver a ver la página**, no solo el guardado. La copia sobre las 61 llamadas de hoy da una mediana de 1 s; con resumen y copia, 155 a 158 ms de mediana | «Sin Kike y sin tocar el contrato» se cayó |
| B a sí misma | Sirvió las 58 llaves del panel desde Rust: 499 a 544 ms. Con el resumen en Python: 394 a 412 | Retiró la reescritura: «cambiar la pregunta rindió más que cambiar el lenguaje» |
| C a B | Unas 40 líneas de Python con menos viajes bajan el guardado de 50 a 22 ms; Rust da 16 | La ventaja que quedaba de Rust casi desaparece |
| A y C a B | De seis errores metidos, dos pasaron la suite y los vio la comparación con Python. Ese juez se va cuando Python se apaga | Aceptado |
| A y B a C | Sus 5 ms miden solo el `POST`; el objeto sirve una de las cinco lecturas que la mesa hace después | Aceptado |
| C a sí misma | Python también puede volver atrás un solo torneo: 6 ms y 80 KB por copia | Retiró una de sus tres ventajas |

## Cómo terminó cada una

- **A:** Python en Render y parar, con otro orden: resumen para la página pública y el admin, inscripciones juntas, copia corta con la regla de podios, vigilante cada hora.
- **B:** retiró la reescritura. «¿Queda un problema real que nombre a Rust? No.»
- **C:** no construir el objeto ahora. Queda escrito como salida, primero para `/live`, si un torneo real tiene cientos de pantallas o reinicios que duelan.

## Por qué cambiaron

Porque se midió lo que la persona hace, no una ruta suelta: guardar y volver a ver, con el panel abierto. En las tres vueltas la medida más dura salió de **mirar qué pide el frontend**, no del backend.

## Lo que quedó flojo

- Todo es local. Nadie vio Render, Neon, Vercel ni un torneo de verdad.
- Las cargas son más duras que las reales; nadie sabe cada cuánto se abre el panel. Casi todas las cifras de «guardar y volver a ver» son de una corrida.
- Tres reinicios llegaron tres veces a Python. Puede ser que tenga razón, o que quien coordina haya planteado mal las otras dos. Un lector externo debería atacar por ahí.
