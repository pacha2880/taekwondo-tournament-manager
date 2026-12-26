# Etapas

Cada etapa termina con `dev` funcionando. Los códigos (`Z1`, `L2`…) son las tareas de [`piezas.md`](piezas.md); las pruebas `R1` a `R12`,
las de [`riesgos.md`](riesgos.md). Los umbrales son propuestas: conviene fijarlos con Pacha **antes** de medir.

**Reglas para todas**

- Una etapa no se abre a menos de dos semanas de un torneo real, y nada se cambia de Python a TypeScript durante uno.
- Se cambia por **grupo de rutas**. La única ruta suelta es cargar un round, que abre el camino en la etapa 2 y toma los mismos bloqueos.
- **Hasta la etapa 8, un arreglo va en los dos lenguajes** y el juez corre contra los dos. Si no, volver atrás lo perdería. Las funciones
  nuevas de un grupo portado esperan.
- **Hay dos puertas sobre la base de `dev`:** `torneos-api-previa`, para las vistas previas de Kike, y `torneos-api-dev`, para su sitio publicado. Un
  grupo se prende primero en la previa.
- El piloto queda vivo hasta el final de la etapa 6: ahí corren las pruebas que necesitan datos inventados o el reloj falso.
- Lo que falla vuelve a Python primero y se investiga después.

## 0 · Preparar

**Qué entra:** `Z1` a `Z8` y, al final, `C1`. Todo en Python, útil aunque la mudanza se cancele.

- El **resumen por torneo**. Cuando Kike lo use en la página del torneo, la portada y el panel, se va la lentitud de hoy.
- La foto de `/live` vence al segundo, para que se entere de lo que escriba otro servidor.
- La suite puede apuntar a un servidor de afuera (`JUEZ_URL`).
- Los combates de una llave y sus rounds salen siempre en el mismo orden. Hoy no está fijado, y eso daría diferencias falsas.
- Las contraseñas del equipo pasan a 19 MiB y se rehacen solas al entrar.
- Una copia diaria y cifrada de la base, restaurada una vez.
- El contrato (`openapi.json`) queda guardado y una prueba avisa si cambia.
- Un round con el cuerpo ilegible y sin `Content-Type` responde 422 y no 500.
- La 0.14.0 y todo esto, publicados en producción (`C1`).

**Comprobar:** la suite pasa igual por dentro y contra un uvicorn aparte.
**Volver atrás:** revertir el PR que falle. `C1` es distinto: volver a la 0.10.0 pide `alembic downgrade` y borra las categorías de poomsae con sus
puntajes (`README`, «Volver atrás»), así que se vuelve restaurando la copia de ese día. Bajar el costo de las contraseñas no rompe las viejas: cada una lleva escrito el suyo.
**Pasa si:** CI en verde y la copia restaurada tiene las mismas filas que el original.

## 1 · Piloto

**Qué entra:** `P0` a `P4`. El esqueleto de TypeScript, quién pregunta y qué puede ver, y tres rutas: cargar un round, que ya se portó en el debate;
la lista de categorías, de la que solo está la consulta; y el resumen por torneo. Se publica en un Worker aparte, `torneos-api-piloto`, con un **proyecto propio de Neon** y datos
inventados. Kike no se entera.

**Comprobar:** `R1` a `R9` contra lo desplegado. Las que deciden:

| Prueba | Pasa con |
|---|---|
| `R1` Dos celulares, el mismo round, 200 veces, y las 23 pruebas de carreras | siempre un `201` y un `409`, ningún dato perdido |
| `R2` Cortar un pedido que espera o tiene el bloqueo | el siguiente guarda, o recibe 503 y guarda al reintentar, antes de 15 s; nada queda a medias |
| `R3` Guardar un round, medido en el Worker | p95 de 150 ms o menos |
| `R5` Treinta minutos sin visitas | Neon se duerme |

**Volver atrás:** borrar el Worker, el Hyperdrive y el proyecto de Neon.

**Se decide aquí:**

- **`R1` o `R2` fallan:** se para. Quedan los cambios en Python de la etapa 0 y el resto de la lista del debate.
- **`R5` falla:** se sigue solo si Pacha acepta Neon Launch, hasta unos 19 USD al mes por base siempre despierta.
- **Todo pasa:** se anota cuánto costó portar cada operación y Pacha decide si sigue.

## 2 · La puerta en `dev`

**Qué entra:** `D1` a `D3`. Las dos puertas reciben todo. Contesta las tres rutas del piloto y pasa el resto al Render de `dev`. El
`openapi.json` que sirve es el mismo de hoy, así Kike genera sus tipos igual.

**Antes:** `dev` en su propio proyecto de Neon (decisión 8), con las escrituras cerradas mientras se copia.

**Kike:** pone la puerta previa en `API_URL` del ambiente *Preview* de Vercel; una semana después, la de `dev` en *Production*.

**Comprobar:** la suite entera pasa a través de la puerta; el `e2e` de Kike pasa contra una puerta local; `/live/stream` llega entero.
**Volver atrás:** Kike devuelve `API_URL` a `https://taekwondo-tournament-manager-dev.onrender.com`. Las tres rutas siguen en Python.
**Pasa si:** una semana de uso normal sin un error que Python no diera.

## 3 · Lecturas públicas

**Qué entra:** `L1` a `L5`: 21 operaciones, 23 contando la lista de categorías y el resumen. `/live` va al final: es la pieza que más cambia por dentro.

**Comprobar:** el juez y, además, el **repaso**: todas las lecturas de `dev` pedidas a Python y a TypeScript, con todos los ids que
existen, sin ninguna diferencia (`igualdad.md`). La prueba de privacidad corre contra el piloto.
**Volver atrás:** `RUTAS_A_PYTHON=get_bracket,…` en la configuración, y publicar. No hay datos que deshacer.
**Pasa si:** repaso con cero diferencias y `R10` (300 pantallas en vivo) con p95 de 2 s o menos.

## 4 · La mesa

**Qué entra:** `M1` a `M6`: retiros, correcciones, llamado, inspección, cola, poomsae, premiación, pesaje y exhibiciones. Es donde un
error cambia quién gana.

**Comprobar:** el juez, el simulador con 200 semillas, el caos de una hora por la puerta y los **gemelos**: la misma partida al azar
contra Python y contra TypeScript, en dos bases, con las mismas respuestas y las mismas tablas al final.
**Volver atrás:** `RUTAS_A_PYTHON`. Las dos versiones escriben las mismas filas con los mismos bloqueos, así que se puede volver en
medio de un torneo de prueba, y se ensaya una vez.
**Pasa si:** gemelos sin diferencias en 1.000 partidas, y Pacha juega un torneo chico de prueba desde dos celulares.
La web no usa todavía la cola, la inspección, poomsae ni la premiación: esas 14 operaciones se juegan con un guion o desde `/docs`.

## 5 · Administración

**Qué entra:** `A1` a `A5`: clubes, áreas, atletas, inscripciones, estructura, ciclo del torneo y el inicio con sorteo.

**Comprobar:** lo mismo que en la 4, más los sorteos con cinta (`igualdad.md`) e iniciar un torneo de 300 inscritos en 3 s o menos.
**Volver atrás:** `RUTAS_A_PYTHON`. Un torneo iniciado por TypeScript lo sigue Python sin saberlo: son las mismas tablas.
**Pasa si:** Kike hace un torneo entero en la previa, de crear a finalizar, y el registro de la puerta muestra que Python solo contestó el login.

## 6 · Identidad, cuentas y correos

**Qué entra:** `I1` a `I4`: login del equipo, usuarios, cuentas de Firebase, bandeja, vigilante, `/docs` y los errores de ruta.
Al final Python ya no recibe nada.

**Comprobar:** `R8` otra vez, ahora con el login de verdad, `R11` (el correo sale en un minuto y Neon duerme) y una cuenta real de Firebase de prueba.
**Volver atrás:** `RUTAS_A_PYTHON`. La nota del próximo cierre la pone la puerta, conteste quien conteste, así que el correo sale igual. El vigilante de
Python sigue encendido hasta que el nuevo mande uno de prueba: pueden convivir, porque el bloqueo de fila hace que cada correo salga una vez.
**Aviso:** desde la etapa 5 el Render de `dev` recibe pocos pedidos y se duerme, y con él su vigilante. Los correos de `dev` pueden atrasarse hasta
que entre `I3`.
**Antes de apagar el Render de `dev`:** Kike cambia sus dos direcciones fijas (`DEFAULT_API_URL` y `api:types`), y esa semana no entra ninguna
migración, porque las corre ese contenedor.
**Pasa si:** el sitio pasa una semana con el Render de `dev` **apagado**.

## 7 · Producción

Son dos cambios, y se hacen separados para saber cuál falló.

**Primero, los datos** (`C2`). Se publica con Python lo último de `dev`, se cierran las escrituras de `dev` (`SOLO_LECTURA`), se pasa a producción lo que Pacha diga que es real, y Kike apunta el
sitio a `https://taekwondo-tournament-manager.onrender.com`. Se deja unos días.
**Volver atrás:** la dirección de `dev`, **solo hasta la primera inscripción real**. Después, lo escrito en producción no está en `dev`: se arregla
adelante.

**Después, el servidor** (`C3`), sin torneo cerca y con una copia de la base hecha ese día:

1. Crear el Worker, el rol de la base, el Hyperdrive y los secretos de producción. La clave `SECRET_KEY` es la de su Render: nadie pierde la
   sesión.
2. Correr el repaso contra producción, sin token y como admin. Así solo lee.
3. Anotar el próximo cierre de los torneos que ya estén abiertos: los abrió Python y nadie lo anotó.
4. Probar por la dirección nueva: `/health`, entrar, ver un torneo.
5. Kike cambia `API_URL` y publica. Se queda a mano ese día: volver atrás depende de él.
6. Poner `CLOSING_EMAILS_WATCHER=off` en el Render de respaldo. Si queda despierto consultando cada minuto, agota Neon hacia el día 17. Al volver
   atrás se enciende de nuevo.
7. Mirar una hora los errores.

**Volver atrás:** Kike devuelve `API_URL` a la dirección de Render de producción. Render queda encendido y con la misma base **hasta que termine un torneo real sin
problemas**, y en ese tiempo todo arreglo va en los dos y no entra ninguna función nueva.
**Pasa si:** un torneo real, o un ensayo con cuatro celulares y veinte personas mirando si no hay uno, sin ningún `5xx`.

## 8 · Apagar Render

**Qué entra:** `F1` a `F4`. El esquema pasa de Alembic a archivos SQL, se borra `app/`, y el código de TypeScript se empaqueta como
contenedor y pasa la suite: esa imagen es el respaldo y la salida a Amazon.

**Punto sin retorno a Python:** la primera migración escrita en SQL. Desde ahí, volver atrás es el contenedor de TypeScript, en Render o
donde sea, o la versión anterior del Worker.
**Pasa si:** la base creada desde los archivos SQL es idéntica a la de Alembic, y nadie llamó a Render en dos semanas.
