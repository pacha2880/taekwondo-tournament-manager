# Etapas

Los códigos (`P1`, `L2`…) son las tareas de [`piezas.md`](piezas.md); las pruebas `R1` a `R10`, las de [`riesgos.md`](riesgos.md). Los umbrales son
propuestas.

**Reglas para todas**

- **Hasta la etapa 4 el sitio publicado no se entera de nada.** Todo ocurre al lado: rama `cloudflare` en este repo, que sale de `dev`, y Workers aparte.
  Se usa una rama y no `dev` porque cada push a `dev` reinicia el Render que lee el público.
- **`app/` no se toca.** Nada de lo que hace falta para mudarse obliga a cambiar Python; sí cambian las pruebas.
- **`dev` se une a `cloudflare`** al congelar las reglas y después de cada arreglo urgente, y se generan de nuevo contrato, esquema y cintas. Si no, se portaría un Python viejo.
- **Sin mejoras.** Se copia lo que hace la app, también lo que parece raro. Lo que se quiera mejorar se anota en `docs/BACKLOG.md`.
- La etapa 4 no se abre a menos de dos semanas de un torneo real.

## 0 · Requisitos

**Qué entra:** `Q1` a `Q4`. Lo indispensable para mudarse sin riesgo.

- **Una copia de cada base de Neon,** la de `dev` y la de producción, y la prueba de que se puede restaurar. Neon gratis solo vuelve 6 horas atrás **[L]**.
- **Un conteo** de qué hay en cada una, para que Pacha diga qué es real (decisión 2).
- **El juez:** la suite de hoy puede apuntar a un servidor de afuera cuya base es un Durable Object.
- **El contrato** (`openapi.json`) guardado, para comparar.
- **Reglas congeladas** en `dev` desde que empieza la etapa 2 (decisión 3), avisado en el propio `dev`.

**Pasa si:** la copia restaurada tiene las mismas filas, y la suite pasa contra un Python aparte igual que hoy.
**Volver atrás:** no cambió nada publicado.

## 1 · Cimientos

**Qué entra:** `P0` a `P5`. El esqueleto, el esquema, quién pregunta y qué puede ver, cuatro operaciones (`login`, `list_categories`, `get_bracket`, `create_round_score`) y los
guiones de mudanza. Se publica como `torneos-api-dev`, y con esos mismos guiones se le carga un torneo inventado de 300 inscritos.

**Comprobar:** `R1` a `R4`, `R6` y `R7` contra lo desplegado. Las que deciden:

| Prueba | Pasa con |
|---|---|
| `R1` Dos celulares, el mismo round, 200 veces, y dos semifinales a la vez, 50 veces | siempre un `201` y un `409`; ningún ganador perdido |
| `R2` Matar el objeto a mitad de una partida | ningún round confirmado se pierde |
| `R3` Guardar un round desde donde corre el sitio | p95 de 150 ms o menos |
| `R4` 20 veces por segundo lo que pide la página de hoy, armado con las lecturas que ya hay, mientras cuatro mesas guardan | sin errores; guardar, p95 de 500 ms o menos |

**Volver atrás:** borrar el Worker.
**Pasa si:** las cuatro pasan; para `R6` y `R7` vale lo que dice `riesgos.md`. Si `R3` o `R4` fallan, se aplica lo que dice `riesgos.md` y se repite antes de portar el resto: cambiar el diseño con cuatro operaciones
hechas es barato; con 91, no. También se anota cuánto costó cada operación, y con eso se le dice a Pacha cuánto falta.

## 2 · Portar todo

**Qué entra:** `L1` a `L5`, `M1` a `M6`, `A1` a `A5` e `I1` a `I4`: las otras 87 operaciones, correos y `/live`. Los grupos van en paralelo, con las dependencias
de `piezas.md`; `G1` cierra. Cada uno se une a la rama `cloudflare` y se publica en `torneos-api-dev`.

**Kike:** cuando estén las 91, pone `torneos-api-dev` en `API_URL` del ambiente *Preview* de Vercel. Antes no: la base de las previas pasaría a ser otra y faltarían rutas.

**Comprobar:** cada PR, con el juez y el contrato (`igualdad.md`). Al cerrar la etapa: la suite entera, el simulador con 200 semillas, el caos una hora,
los **gemelos** (la misma partida al azar contra Python y contra TypeScript) sin diferencias en 1.000 partidas, y el `e2e` de Kike.
**Volver atrás:** Kike devuelve la previa a Render. El sitio publicado nunca cambió.
**Pasa si:** todo lo anterior, y los diez errores metidos a propósito fueron vistos.

## 3 · Ensayo general

**Qué entra:** `E1` a `E4`. Se hace en `torneos-api`, el Worker que será el definitivo, con copias de los datos en objetos que se llaman `ensayo-1` y `ensayo-2`.

1. **Practicar el cambio completo dos veces,** con la lista de la etapa 4 y un reloj. La base que se cierra es una rama de Neon, no la de verdad. **Sin la clave de Brevo:** los datos son reales y los correos también lo serían.
2. **Practicar la vuelta:** jugar unas horas sobre el ensayo y traer los datos a Postgres. Tienen que coincidir con el objeto fila por fila.
3. **El repaso:** todas las lecturas, con todos los ids que existen, pedidas a Python y a TypeScript sobre los mismos datos. Ninguna diferencia.
4. **Carga y pantallas:** `R4` otra vez, con las 91 operaciones y la página de verdad, `R5` y `R8` con 300 pantallas en vivo. `R10`, el correo, en `torneos-api-dev` con datos inventados.
5. **La copia diaria** a R2 anda, y se restauró una (`R9`). También se volvió un ensayo a un minuto anterior con `restaurar`.
6. **Pacha juega un torneo chico** desde dos celulares, en las previas de Kike: crear, inscribir, pesar, sortear, pelear, premiar y finalizar.

**Al terminar:** vaciar los objetos de ensayo, que tienen datos reales. Su historia de 30 días y sus copias en R2 vencen solas; las copias se pueden borrar a mano.
**Volver atrás:** no cambió nada publicado.
**Pasa si:** los dos cambios y la vuelta salieron sin improvisar nada, y Pacha dio el sí a la fecha.

## 4 · El cambio

Una noche sin torneo cerca, con Pacha y Kike disponibles (`C1`, `C2`). Reservar dos horas; mover los datos son segundos y el resto es comprobar. **Durante ese rato el
sitio se ve, pero guardar da error**: hay que avisarlo antes.

Días antes: `oficial-1` ya existe, vacío y cerrado, `BASE` apunta a él y una lectura le tarda lo mismo que a `torneos-api-dev`.

1. **Cerrar las escrituras** en Neon (`cerrar.sql`). Probar que una escritura falla y una lectura no.
2. **Copia** de la base que se muda, con `pg_dump`, y una rama de Neon llamada `antes-del-cambio`. Después de cerrar y no antes: así no se escapa nada.
3. **Pasar los datos** a `oficial-1` y compararlos: mismas filas y mismo contenido en las 19 tablas. Si algo difiere: vaciar, corregir y repetir, o abrir Neon e irse a dormir.
4. **Repaso** de todas las lecturas contra Render, que sigue leyendo.
5. **Kike cambia `API_URL`** en *Production* y publica. El objeto sigue cerrado: ver el sitio, entrar como admin, mirar `/health` y el registro.
6. **Poner `BREVO_API_KEY`** y **abrir** el objeto; eso pone la alarma del próximo cierre de inscripciones. Pacha corrige algo chico. **Desde aquí volver atrás ya no es gratis.**
7. Mirar los errores una hora.

**Volver atrás, antes del paso 6:** abrir las escrituras en Neon (`abrir.sql`) y devolver `API_URL` a `https://taekwondo-tournament-manager-dev.onrender.com`.
**Después del paso 6,** el guion de vuelta, en este orden: cerrar el objeto, volcarlo, cargarlo en Neon, comparar, abrir Neon, y Kike devuelve `API_URL`. Es lo
que se practicó en la etapa 3, también contra una base cerrada.
**Pasa si:** una hora sin un `5xx`.

## 5 · Guardia

Render y Neon quedan quietos, con la base cerrada y nadie escribiendo. **No se borra nada.** Las reglas siguen congeladas, pero solo hasta el fin de esta etapa.

**Comprobar:** cada mañana, la copia del día y los errores del Worker. Una vez por semana se corre el guion de vuelta contra una rama de Neon, para saber que sigue sirviendo; solo lee el objeto.
**Volver atrás:** el guion de vuelta. Un arreglo hecho en TypeScript que cambie una regla se hace también en Python, o volver lo perdería.
**Pasa si:** un torneo real terminó sin problemas, o un mes de uso y un ensayo con cuatro celulares y veinte personas mirando. Al pasar, se quita `LLAVE_DE_MUDANZA`.

## 6 · Cierre

**Qué entra:** `F1` a `F4`. El juez deja de depender de `app/`; se borran `app/`, Alembic y el `Dockerfile` de Python; se ponen al día los documentos.

**Orden que importa:** Render construye y migra con cada push a `main` **[C]**. Primero, dos semanas sin que nadie llame a Render, mirando su registro. Después Pacha suspende los dos servicios, y recién ahí se une `cloudflare` a `dev` y
`dev` a `main`. Neon se borra al final, con una última copia guardada.
**Volver atrás:** ya no se puede en minutos. Quedan la última copia de Neon y el historial de git.
**Pasa si:** la suite pasa sin importar `app` y el sitio sigue igual con Render suspendido.
