# Recomendación

26 de diciembre de 2026. Sale de cuatro debates y de las medidas de `hechos.md`. **Todo se midió en local; nada en Render, Neon, Vercel ni Cloudflare.**

## Respuesta corta

**Quedarse en Python sobre Render y hacer una lista corta y cerrada de cambios. Después, parar.** Ni migrar a Rust ni pasar a Workers por ahora.

Lo que frena al sistema no es el lenguaje ni la plataforma: es que la página pública y el panel del admin preguntan **llave por llave**, 58 veces por carga. Eso compite con la mesa por el mismo servidor.

| Guardar un round y volver a verlo, con público y el panel abierto (0,5 CPU) | Hoy | Con los tres primeros cambios |
|---|---|---|
| p95, carga suave | 3,0 s | 0,31 s |
| CPU usada | 80 % | 14 % |
| Abrir el panel del admin | 5,1 s | 0,33 s |

Una corrida; con carga dura, dos corridas dan la misma dirección (`hechos.md`, 14).

## El plan, en orden

| # | Qué | Tamaño | Quién | Cómo se sabe que alcanzó |
|---|---|---|---|---|
| 1 | **Un resumen por torneo:** combates y pendientes por categoría en un pedido. Solo agrega al contrato | unas 35 líneas y sus pruebas | backend | mismos números que `fetchCategoryStats` en el torneo sembrado |
| 2 | **Inscripciones con atleta y club juntos** en `_select_registrations` | 1 línea | backend | de 325 consultas a un número fijo |
| 3 | **Kike usa el resumen** en la página pública, la portada y el panel del admin | tres llamadas | Kike | la página del torneo hace menos de 10 pedidos |
| 4 | **Copia corta de cada respuesta pública** (1 a 5 s), con podios y ranking que se rehacen si alguien escribió | 81 líneas y sus pruebas | backend | ningún podio viejo tras una final |
| 5 | **El vigilante de correos deja de consultar cada minuto:** cada hora, o hasta el próximo cierre | 1 línea, o unas 20 | backend | Neon se duerme cuando no hay visitas |
| 6 | **El formulario de la mesa no pierde los puntos** si falla la red | unas 10 líneas | Kike | en modo avión, los puntos siguen en pantalla |
| 7 | **Render Starter** el mes del torneo, 7 USD. **Después del 5:** antes, un servidor siempre despierto agota la base gratis hacia el día 17 | – | Pacha | – |

El 1 y el 3 van juntos: sin Kike, el resumen no sirve. El 4 sin el 3 no alcanza: la mesa sigue esperando 1 s de mediana. La copia supone **un solo proceso**; con dos hay que llevar la versión a Postgres
(`prototipos/foto/corregida/`).

**Cuándo parar.** Un ensayo de una tarde con `dev` en Render Starter: cuatro celulares, el panel abierto, veinte personas mirando y un reinicio en medio. Si guardar y volver a ver queda en medio segundo o menos en el 95 % de
los casos y no hay ningún `5xx`, se deja de optimizar. El umbral es una propuesta, no una medida.

**Baratos y opcionales:** guardar con menos viajes a la base (unas 40 líneas, de 50 a 22 ms); una prueba que avise de escrituras sin bloquear el torneo (`medidas/guardia_de_bloqueos.py`); `assert_never` con mypy en los estados
del combate. No hacen falta para el torneo.

**Dónde rinde el tiempo que sobra:** publicar 0.11 a 0.14, que esperan en `dev`; decidir con Abel las cuatro dudas marcadas A en `docs/BACKLOG.md`, que cambian quién gana; y el ensayo.

## Por qué no Rust

- Rust habría evitado **7 de los 50** errores ya corregidos. Python con una guardia y tipos cerrados ve casi lo mismo.
- La página de hoy servida por Rust se queda en unas 8 cargas por segundo con la CPU al 24 %: manda la espera de la base.
- Guardar baja a 16 ms en Rust y a 22 en Python con menos viajes.
- Reescribir dejó de ser caro: podios, poomsae y ranking tomaron 27 minutos. Pero se pierde el contrato que sale solo del código y el juez que ve las diferencias, y nadie pudo nombrar un problema del proyecto que lo pida.

## Por qué no Workers, por ahora

- Ninguna ventaja medida la nota la mesa, y no arregla las 58 preguntas.
- Llama Vercel, no el teléfono: estar en el borde no acerca nada a Bolivia.
- Lo que sí daría es seguir en pie si Render cae, y aguantar cientos de pantallas en vivo. Nadie mostró que haga falta.

## Si igual se pasa a Cloudflare

**Lenguaje: TypeScript.** Rindió igual que Rust con menos código, comparte lenguaje y tipos con Kike y se puede pasar ruta por ruta con Python atendiendo el resto. **Rust** solo si Pacha va a tocar el código a mano y lo prefiere por
venir de C++. **Python** es la mudanza más chica (4 de 73 archivos), pero en WebAssembly la contraseña del equipo pasa los 128 MB y gasta hasta 3,7 veces más CPU: solo si una prueba desplegada lo desmiente.

**Base: no migrarla. Seguir en Neon**, por Hyperdrive y con su caché apagada. Así Python y TypeScript escriben a la vez durante el cambio. D1 no tiene transacciones que lean, decidan y escriban, y sin cuidado perdió ganadores.
Un Durable Object es lo más rápido y simple para guardar, pero obliga a cambiar todo en un día. Quedaría para `/live`.

## Supabase

**Por ahora no, ni mudándonos ni quedándonos en Render.** Es un buen Postgres, pero hace lo mismo que Neon para esta app:

- **Gratis:** no se agota por horas, que es su mejor punto, pero se pausa tras una semana quieta y **no tiene copias de seguridad**. Con datos de menores, no. Neon gratis vuelve hasta 6 horas atrás.
- **Pro:** 25 USD al mes con copia diaria. Neon siempre despierto son unos 19 y vuelve a cualquier punto de 7 días; con el cambio 5, puede ser 0.
- Su login repetiría Firebase, y su API automática y sus permisos por fila repetirían en SQL las reglas que viven en Python.

**Cuándo sí:** si se quiere base, archivos y copias en una sola cuenta de precio casi fijo. Para las fotos, `docs/BACKLOG.md` ya piensa en Cloudflare R2. Mudarse después es barato: es el mismo Postgres, cambia la cadena de
conexión (pooler en modo sesión) y volcar y restaurar tomó un segundo en local.

## Qué evidencia cambiaría esto

| Si pasa esto | Entonces |
|---|---|
| Con los cambios 1 a 4, el ensayo no cumple y la CPU está llena de Python, no de esperas | Rust o SQL a mano, empezando por las lecturas |
| Falla por esperas a la base, aun con pocos viajes | Durable Object por torneo (`prototipos/objeto/`) |
| Un reinicio o una caída de Render frena a la mesa en un torneo real | lo mismo, primero en sombra |
| Hacen falta cientos de pantallas en vivo a la vez | Durable Object solo para `/live` |
| Varios torneos grandes a la vez no entran en 1 CPU | dos procesos, y la versión en Postgres |
| La mesa dice que la señal le impidió cargar | reglas en el celular (53 líneas de TypeScript) y una clave por envío |
| Tras arreglar el vigilante, Neon igual pasa de 100 CU-hora al mes | comparar Neon Launch con Supabase Pro |

## Lo que decide Pacha

1. **Si se hace el plan**, empezando por un PR a `dev` con los cambios 1, 2 y 4.
2. **Los 7 USD** de Render Starter el mes del torneo.
3. **Con Abel:** si el correo de cierre puede salir hasta una hora tarde. Si no, el cambio 5 usa la versión de 20 líneas.
