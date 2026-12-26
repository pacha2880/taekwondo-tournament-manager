# Cómo se demuestra que responde igual

«Igual» es: mismo código, mismo JSON por valor, mismas cabeceras que alguien usa (`WWW-Authenticate`, `ETag`, `Content-Type`) y **las mismas
filas en la base después**. La lista corta de diferencias aceptadas está en `diseno.md`.

Hay cinco comparaciones. Cada una ve lo que las otras no.

| | Compara | Ve | No ve | Cuándo |
|---|---|---|---|---|
| **Juez** | la suite de hoy contra el servidor de afuera | los casos que ya nos importaron | lo que nadie pensó | cada PR |
| **Contrato** | los dos `openapi.json` y los tipos de Kike | un campo, enum o texto distinto | lo que hace | cada PR |
| **Cintas** | una regla pura, con las mismas entradas y el mismo azar | sorteo, medallas, avance, estructura | permisos y base | cada PR |
| **Gemelos** | la misma partida al azar en dos bases, una por lenguaje | combinaciones raras y qué queda escrito | dos personas a la vez | al cerrar un grupo que escribe |
| **Repaso** | todas las lecturas de `dev`, con todos los ids que existen | datos viejos y reales | escrituras y `/account` | antes de cambiar un grupo de lectura |

Dos personas a la vez las prueban las 23 pruebas de `tests/chaos/test_concurrent_requests.py`, que son parte del juez.

## El juez

**[M]** Ya funciona, con un boceto (`pruebas/juez/`): la suite corre en un proceso, Python en otro, y comparten la base de Postgres.

| Suite contra un Python de afuera | Resultado |
|---|---|
| API y unidades, 398 pruebas | 391 pasan, 7 no |
| De esas, las que de verdad llaman al servidor | 353 |
| Simulador, 62 pruebas | 62 pasan |
| Carreras de pedidos, 23 pruebas | 23 pasan |
| Otras carreras, 16 pruebas | 15 pasan, 1 no |

El organizador caótico no se corrió así: tiene su propio cliente y hay que adaptarlo. De las que faltan, 6 son de reglas del repo y no
hablan con un servidor, y una de privacidad espera un flujo que dura 30 minutos si no se le acorta el tiempo por dentro. **Las 7 que fallan y las otras 2 cambian una pieza de Python por dentro.** `Z1` las adapta o les escribe su par en TypeScript:

| Prueba | Qué toca |
|---|---|
| tres de `test_api_live.py`, una de `test_privacy.py` | la versión en memoria y la duración del flujo |
| `test_api_exhibition.py`, borrar con otro pedido en medio | un bloqueo parchado; queda cubierta por las carreras |
| `test_api_accounts.py`, `test_api_team_users.py`, `test_closing_emails.py` | variables de entorno por prueba |
| `test_concurrent_accounts.py`, tope por cuenta | el tope, bajado para la prueba |

**[M]** Y con la puerta de TypeScript en medio, contestando los rounds y pasando el resto: 61 de 61 pruebas de API en Node, las mismas 61 en
`workerd`, y las 23 de carreras en los dos.

**Cómo queda:** `JUEZ_URL` le dice a la suite a quién preguntar. La hora viaja en `X-Test-Now`. La base se limpia con `TRUNCATE` y solo si su
nombre termina en `_test`. Una segunda variable, `JUEZ_PORTADAS_URL`, manda solo las rutas portadas al Worker del piloto y el resto a un Python
local con la misma base. Los tokens de Firebase los firma la suite con una clave inventada; el Worker recibe la pública en `FIREBASE_TEST_JWK`.

**Que el juez no se engañe:** antes de creerle se le meten a mano diez errores a la versión de TypeScript (un bloqueo menos, un `>` por `>=`, un
enum cambiado) y tiene que ver los diez. El que se le escape se vuelve prueba.

## Las cintas

Una función pura se compara guardando entradas y salidas de Python en un archivo y repitiéndolas en TypeScript.

El sorteo usa azar, así que se graba también cada número que pidió. TypeScript recibe esa cinta en lugar de sus dados: si pide en otro orden o
con otro límite, falla. **[M]** 20.000 sorteos de 2 a 70 atletas, de 1 a 12 clubes, con y sin descalificados: ninguno distinto (`pruebas/sorteo/`).

Lo mismo para medallas y podio, avance de llave, ganador de una corrección, estructura de categorías, estado del torneo, hora estimada y encaje
de un atleta. Las cintas se guardan chicas, unas 500 por regla, y se generan de nuevo mientras exista Python.

## Los gemelos

Se parte de dos bases iguales y una secuencia al azar del simulador. Cada acción va a los dos, se comparan las respuestas y, al final, las
tablas fila por fila. Las horas usan el mismo `X-Test-Now`. Para el
sorteo, `X-Test-Seed` cambia los dados de los dos lados por el mismo generador chico, escrito en Python y en TypeScript: así las llaves salen
iguales. En Python vive en el arranque de pruebas (`Z1`), no en `app/`.

El debate ya tiene uno para rounds y retiros (`debate/prototipos/typescript/dos.py`): 301 pedidos, ninguno distinto. Hay que extenderlo al resto.

## El repaso

Un guion lee de la base todos los ids, arma todas las lecturas posibles (sin token, con token de admin y, en `dev`, con un usuario de prueba por
rol) y se las pide a Render y al Worker. **Deja afuera `/account`:** leer ahí crea o actualiza la cuenta. En producción va sin token y como admin. Guarda solo la ruta y el campo que difiere, **nunca el valor**. Si algo difiere, repite esa ruta una vez: alguien pudo escribir en
medio.

Reemplaza al «modo sombra», que en `dev` vería muy pocos pedidos.
