# Cómo se demuestra que responde igual

«Igual» es: mismo código, mismo JSON por valor, mismas cabeceras que alguien usa (`WWW-Authenticate`, `ETag`, `Content-Type`) y **las mismas
filas en la base después**. La lista corta de diferencias aceptadas está en `diseno.md`.

Como el cambio es de una vez, esto pesa más que antes: no va a haber un mes con las dos versiones contestando. Hay seis comparaciones y cada una ve lo que las
otras no.

| | Compara | Ve | No ve | Cuándo |
|---|---|---|---|---|
| **Juez** | la suite de hoy contra el servidor nuevo | los casos que ya nos importaron | lo que nadie pensó | cada PR |
| **Contrato** | los dos `openapi.json` y los tipos de Kike | un campo, enum o texto distinto | lo que hace | cada PR |
| **Cintas** | una regla pura, con las mismas entradas y el mismo azar | sorteo, medallas, avance, estructura | permisos y base | cada PR |
| **Gemelos** | la misma partida al azar en Python y en TypeScript | combinaciones raras y qué queda escrito | dos personas a la vez | al cerrar un grupo que escribe |
| **Datos** | cada fila de Neon contra lo que quedó en el objeto | algo perdido o cambiado en el viaje | cómo se muestra | en cada ensayo y la noche del cambio |
| **Repaso** | todas las lecturas, con todos los ids que existen, sobre los mismos datos | datos viejos y reales | escrituras y `/account` | en cada ensayo y la noche del cambio |

Dos personas a la vez las prueban las 23 pruebas de `tests/chaos/test_concurrent_requests.py`, que son parte del juez.

## El juez

`JUEZ_URL` le dice a la suite a quién preguntar. **[M]** Contra un Python en otro proceso ya funciona (`pruebas/juez/`): de 398 pruebas de API y unidades (las 406 menos 8 que no hablan con un servidor o se cuelgan) pasan 391;
del simulador, 62 de 62; de carreras de pedidos, 23 de 23.

**Lo que faltaba saber era la base.** Muchas pruebas preparan o miran la base con SQLAlchemy, y Python no puede abrir la de un Durable Object. La salida son 140 líneas (`pruebas/mudanza/remota.py`): un
controlador que le hace creer a SQLAlchemy que habla con SQLite, y manda cada consulta por HTTP a una ruta de prueba del objeto. **[M]** Con él, el Python de hoy guardó en un objeto
local y pasaron las 406 pruebas de API y unidades y las 62 del simulador: leen y escriben ahí sin cambiar una línea.

**El andamio.** Casi toda prueba empieza creando un torneo, inscribiendo y sorteando, que son las últimas rutas en portarse. Por eso, solo en pruebas, el Worker pasa lo que todavía no está portado al
Python de hoy, que guarda **en el mismo objeto** con ese controlador. **[M]** Con cargar un round en
TypeScript y las otras 90 en Python pasaron 64 de 64 pruebas, 212 rounds (`pruebas/andamio/`). Cada ruta se juzga así apenas se porta. Con las 91 listas el andamio se quita y la suite corre entera otra vez, y ahí recién valen las
carreras: con Python en el medio no hay un solo dueño de los datos.

- **Cada proceso usa su propio objeto** (`X-Test-Base`), así que las partes corren a la vez sin estorbarse.
- La hora viaja en `X-Test-Now` y el azar del sorteo en `X-Test-Seed`. Los tokens de Firebase los firma la suite con una clave inventada; el Worker recibe la pública.
- **Las 7 que no pasan contra un servidor de afuera** cambian una pieza de Python por dentro. `Q1` las adapta o les escribe su par en TypeScript:

| Prueba | Qué toca |
|---|---|
| tres de `test_api_live.py`, una de `test_privacy.py` | la versión en memoria y la duración del flujo |
| `test_api_exhibition.py`, borrar con otro pedido en medio | un bloqueo parchado; queda cubierta por las carreras |
| `test_api_accounts.py`, `test_api_team_users.py`, `test_closing_emails.py` | variables de entorno por prueba |

Otras no aplican al servidor nuevo y se quedan con Python hasta la etapa 6: bloqueos de Postgres, `SKIP LOCKED`, la dirección de la base. Lo que cubren se prueba de otra forma en `ts/`: `Q1` deja la lista escrita, una por una. **Y otra lista: las que dan verde sin llamar al
servidor,** como `test_closing_emails.py` y `test_mailer.py`, que corren el vigilante de Python por dentro. Contra TypeScript no prueban nada: `I3` las rehace con la alarma y un Brevo fingido.
`test_privacy.py` espera en su primera prueba un flujo de 30 minutos si no se le acorta el tiempo. El organizador caótico tiene su propio cliente y lo adapta `Q1`.

**Que el juez no se engañe:** antes de creerle se le meten a mano diez errores a la versión de TypeScript (un `await` en el medio de una escritura, un `>` por `>=`, un
enum cambiado) y tiene que ver los diez. El que se le escape se vuelve prueba.

## Las cintas

Una función pura se compara guardando entradas y salidas de Python en un archivo y repitiéndolas en TypeScript.

El sorteo usa azar, así que se graba también cada número que pidió. TypeScript recibe esa cinta en lugar de sus dados: si pide en otro orden o
con otro límite, falla. **[M]** 20.000 sorteos de 2 a 70 atletas, de 1 a 12 clubes, con y sin descalificados: ninguno distinto (`pruebas/sorteo/`).

Lo mismo para medallas y podio, avance de llave, ganador de una corrección, estructura de categorías, estado del torneo, hora estimada y encaje
de un atleta. Las cintas se guardan chicas, unas 500 por regla, y se generan de nuevo mientras exista Python.

## Los gemelos

Se parte de dos bases iguales y una secuencia al azar del simulador. Cada acción va a los dos, se comparan las respuestas y, al final, las
tablas fila por fila con la comparación de `mudanza/`. Las horas usan el mismo `X-Test-Now`. Para el
sorteo, `X-Test-Seed` cambia los dados de los dos lados por el mismo generador chico, escrito en Python y en TypeScript. En Python vive en el arranque de pruebas (`Q1`), no en `app/`.

El debate ya tiene uno para rounds y retiros (`debate/prototipos/typescript/dos.py`): 301 pedidos, ninguno distinto. Hay que extenderlo al resto.

## Los datos

**[M]** Los guiones de `pruebas/mudanza/` llevaron de Postgres a SQLite y de vuelta la base que dejó cada prueba de la suite: 355 bases, 101.365 filas, ninguna distinta. La de un torneo de 300 inscritos, 4.703 filas, hizo el
viaje entero pasando por el objeto: 0,2 s sacarla, 0,1 cargarla, 0,3 devolverla.

No es un muestreo: se comparan todas las filas, como texto, y también los contadores de cada tabla. La noche del cambio se corre lo mismo, y sin cero diferencias no se sigue.

## El repaso

Un guion lee todos los ids, arma todas las lecturas posibles (sin token, con token de admin y con un usuario de prueba por
rol) y se las pide a Python y al Worker sobre los mismos datos. Guarda solo la ruta y el campo que difiere, **nunca el valor**.

- **En los ensayos,** Python corre en la PC de Pacha contra la copia, con todos los roles.
- **La noche del cambio,** contra el Render publicado, que ya no puede escribir. Va sin token y como admin.
- **Deja afuera `/account`:** leer ahí crea o actualiza la cuenta. Esa parte la cubren el juez y los gemelos.
- Los datos que dependen de la hora se piden a los dos en el mismo segundo; si algo difiere, se repite esa ruta una vez.
