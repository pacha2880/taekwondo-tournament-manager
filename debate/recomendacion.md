# Recomendación

26 de diciembre de 2026. Sale de cuatro debates y de las medidas de `hechos.md`. **Todo se midió en local; nada en Render, Neon, Vercel ni Cloudflare.**

## Respuesta corta

**Quedarse en Python sobre Render y hacer una lista corta y cerrada de cambios. Después, parar.** Ni migrar a Rust ni pasar a Workers por ahora.

Lo que frena al sistema no es el lenguaje ni la plataforma: es que la página pública y el panel del admin preguntan **llave por llave**, 58 veces por carga. Eso compite con la mesa por el mismo servidor.

| Con 0,5 CPU, la página del torneo cada 2 s y el panel cada 20 s | Hoy | Con los cambios 1 a 3 |
|---|---|---|
| Guardar un round y volver a verlo, p95 | 3,0 y 5,1 s | 0,35 s |
| CPU usada | 80 y 94 % | 14 % |
| Abrir el panel del admin | 5,1 y 6,9 s | 0,28 s |

Con las mesas guardando seis veces más seguido la mejora es la misma: 0,31 y 0,35 s contra 4,9 y 9,3 (`hechos.md`, 14, «La comparación de cierre»). Con mucha gente mirando llaves distintas hace falta además el cambio 8.

## El plan, en orden

**Antes de todo: decidir qué servicio atiende el torneo.** Producción está en 0.10.0: no tiene el arreglo del atasco de 30 s (PR #59) ni el vigilante de correos. Si el torneo va por producción, hay que publicar `dev`, y otra vez con
estos cambios adentro antes del ensayo.

| # | Qué | Tamaño | Quién | Cómo se sabe que alcanzó |
|---|---|---|---|---|
| 1 | **Un resumen por torneo:** por categoría, inscritos, atletas, combates y pendientes, en un pedido. Solo agrega al contrato | unas 35 líneas y sus pruebas | backend | mismos números que `fetchCategoryStats` en el torneo sembrado |
| 2 | **Inscripciones con atleta y club juntos** en `_select_registrations` | 1 línea | backend | de 325 consultas a un número fijo |
| 3 | **Kike usa el resumen** en la página pública del torneo (en curso y en pesaje, que hoy hace 129 pedidos), la portada y el panel del admin | cuatro llamadas | Kike | cada página hace menos de 10 pedidos |
| 4 | **El formulario de la mesa no pierde los puntos** si falla la red | unas 10 líneas | Kike | en modo avión, los puntos siguen en pantalla |
| 5 | **Una copia diaria de la base fuera de Neon.** El plan gratis solo vuelve 6 horas atrás, y hay datos de menores | un trabajo programado | backend | se restauró una vez en una base vacía |
| 6 | **El vigilante de correos duerme hasta el próximo cierre** en lugar de consultar cada minuto | unas 20 líneas | backend | Neon se duerme cuando no hay visitas |
| 7 | **Render Starter** el mes del torneo, 7 USD | – | Pacha | – |
| 8 | **Una copia corta de cada respuesta pública** (1 a 5 s), si se esperan más de unas 25 personas mirando a la vez | 81 líneas y sus pruebas | backend | ningún podio viejo tras una final |

- **El 1 y el 3 van juntos.** Si Kike no puede pronto, un tope de 3 lecturas a la vez y el cambio 2 ayudan a medias: con la carga dura, 1,6 s de mediana en lugar de 4.
- **El 6 va antes que el 7.** Con un servidor siempre despierto, consultar cada minuto agota la base gratis hacia el día 17. No alcanza con subir el intervalo a una hora: con el Render gratis, que se duerme, un correo podría salir
  días después. Tiene que despertarse, **después del `commit`**, al abrir y al cerrar inscripciones, al cambiar el plazo y al reintentar la bandeja, y
  seguir cada minuto si quedan correos pendientes. `/docs` promete «como mucho un minuto».

- **El 8 depende del público.** Cada página abierta se refresca cada 5 s, y la caché de Vercel junta solo a quienes miran **la misma** página. Sin la copia, el servidor aguantó 5 páginas por segundo y con 10, repartidas en llaves
  distintas, la mesa esperó 8 s; con la copia, 0,18. Son 25 a 50 personas. Un torneo de 300 inscritos probablemente las tenga. Es la pieza con más riesgo: supone un solo proceso y, si la base falla, muestra datos de hasta 120 s
  antes. El prototipo está en `prototipos/copia/corregida/copia_podio.py`.

**Cuándo parar.** Un ensayo de una tarde con el servicio elegido en Render Starter: cuatro celulares, el panel abierto, veinte personas mirando y un reinicio en medio. Si guardar y volver a ver queda en medio segundo o menos en el 95 %
de los casos y no hay ningún `5xx`, se deja de optimizar. Se mide con un guion que hace el guardado y las cinco lecturas de la mesa contra Render, y se resta la red. El umbral es una propuesta, y **se fijó después de ver los
resultados**: una réplica pedía 300 ms y en local dio 310 a 350, con cargas más duras que la real.

**Baratos y opcionales:** guardar con menos viajes a la base (unas 40 líneas, de 50 a 22 ms); una prueba que avise de escrituras sin bloquear el torneo (`medidas/guardia_de_bloqueos.py`); `assert_never` con mypy en los estados del
combate.

**Dónde rinde el tiempo que sobra:** decidir con Abel las cuatro dudas marcadas A en `docs/BACKLOG.md`, que cambian quién gana, y el ensayo en el local.

## Por qué no Rust

- Habría evitado **7 de los 50** errores ya corregidos, y 2 a medias. Python con una guardia y tipos cerrados ve casi lo mismo.
- **Cambiar la pregunta rindió más que cambiar el lenguaje:** el panel con sus 58 llaves servidas por Rust tardó 499 y 544 ms; con un solo resumen en Python, 394 y 412.
- Guardar baja a 16 ms en Rust y a 22 en Python con menos viajes a la base.
- Reescribir dejó de ser caro: podios, poomsae y ranking tomaron 27 minutos. Pero se pierde el contrato que sale solo del código y el juez que ve las diferencias, y nadie pudo nombrar un problema del proyecto que lo pida.

## Por qué no Workers, por ahora

- Ninguna ventaja medida la nota la mesa, y no arregla las 58 preguntas.
- Llama Vercel, no el teléfono: estar en el borde no acerca nada a Bolivia.
- Lo que sí daría es seguir en pie si Render cae, y más holgura con muchas pantallas en vivo. Nadie mostró que haga falta: Python en local ya llevó 500 pantallas con 0,5 CPU.

## Si igual se pasa a Cloudflare

Cuesta 5 USD al mes y, en el camino gradual, se suma a Render.

**Lenguaje: TypeScript, si se acepta reescribir.** Con Postgres guarda en 27 y 31 ms contra 23 y 26 de Rust, y dentro de un Durable Object empatan: la velocidad no decide. Decide que comparte lenguaje y tipos con Kike y que se puede
pasar ruta por ruta con Python atendiendo el resto. Se portaron 2 rutas de 91 operaciones, así que el costo entero no se conoce. **Rust** solo si Pacha va a tocar el código a mano y lo prefiere por venir de C++. **Python** es la
mudanza más chica, 4 de 73 archivos, y la primera opción **si no se quiere reescribir nada**. Pero en WebAssembly gasta hasta 3,7 veces más CPU, y al simular la contraseña del equipo la memoria llega al tope de 128 MB o lo pasa:
antes hay que desplegar una prueba.

**Base: no migrarla. Seguir en Neon**, por Hyperdrive y con su caché apagada. Así Python y TypeScript escriben a la vez durante el cambio. D1 no tiene transacciones que lean, decidan y escriban, y sin cuidado perdió ganadores. Un
Durable Object es lo más rápido y simple para guardar, pero obliga a cambiar todo en un día. Quedaría para `/live`.

## Supabase

**Por ahora no, ni mudándonos ni quedándonos en Render.** Es un buen Postgres, pero hace lo mismo que Neon para esta app.

| Al mes | Neon | Supabase |
|---|---|---|
| Gratis | 100 CU-hora; vuelve 6 horas atrás | sin tope de horas, su mejor punto; se pausa tras una semana quieta y **no tiene copias** |
| Pago | unos 19 USD siempre despierto; vuelve a cualquier punto de 7 días | 25 USD; copia diaria |

En los dos planes gratis hace falta la copia propia del cambio 5. Con ella y el cambio 6, Neon gratis alcanza y no hay que mudar nada. El login de Supabase repetiría Firebase, y su API automática y sus permisos por fila repetirían en
SQL las reglas que viven en Python.

**Cuándo sí:** si se quiere base, archivos y copias en una sola cuenta de precio casi fijo. Para las fotos, `docs/BACKLOG.md` ya piensa en Cloudflare R2. Mudarse después es barato: es el mismo Postgres, cambia la cadena de conexión
(pooler en modo sesión), y volcar y restaurar tomó un segundo en local.

## Qué evidencia cambiaría esto

| Si pasa esto | Entonces |
|---|---|
| El público es chico, o los pedidos contados en Render no pasan de 5 páginas por segundo | sobra el cambio 8 |
| Con todo puesto, el ensayo no cumple y la CPU está llena de Python, no de esperas | 1 CPU por 25 USD ese mes (sin medir con la mesa); después SQL a mano, y al final Rust |
| Falla por esperas a la base, aun con pocos viajes | un Durable Object por torneo (`prototipos/objeto/`) |
| Un reinicio o una caída de Render frena a la mesa en un torneo real | lo mismo, primero en sombra |
| Más de 500 pantallas en vivo, o `/live` frena a la mesa en el ensayo | un Durable Object solo para `/live` |
| Varios torneos grandes a la vez no entran ni en 1 CPU | dos procesos, y la versión en Postgres |
| La mesa dice que la señal le impidió cargar | reglas en el celular (53 líneas de TypeScript) y una clave por envío |
| Con el vigilante arreglado, Neon igual pasa de 100 CU-hora al mes | comparar Neon Launch con Supabase Pro |
| Render avisa que se acaban los 5 GB de salida del mes | comprimir las respuestas y revisar qué pide cada página |

## Lo que decide Pacha

1. **Si se hace el plan**, empezando por un PR a `dev` con los cambios 1 y 2.
2. **Si el torneo va por producción o por `dev`.**
3. **Los 7 USD** de Render Starter el mes del torneo.
