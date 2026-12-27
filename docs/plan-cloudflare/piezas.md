# Tareas

Cada una es un PR a la rama `cloudflare` que un agente puede tomar sin saber nada más que este repo.

## Cómo tomar una

1. Lee `CLAUDE.md`, `diseno.md` entero y, de `igualdad.md`, «El juez». Tu tarea dice de qué archivos de Python sale.
2. Porta en este orden: la regla a `rules/` con su cinta, las consultas a `store/`, la entrada y salida a `contract/`, la ruta a `routes/`.
3. **Copia lo que hace el código, no lo que dice un documento.** Si parece un error, anótalo en `docs/BACKLOG.md` y pórtalo igual. No mejores nada.
4. No cambies `app/` ni otra tarea en curso. `routes/index.ts` es el único archivo que todas tocan: una línea cada una.
5. Junta consultas: ninguna ruta hace una por fila. No es una mejora de paso: mientras el objeto trabaja, los demás esperan.

**Lista cuando:** las pruebas que tu ruta tiene en `inventario.md` pasan con el andamio (lo no portado lo contesta Python sobre el mismo objeto; `igualdad.md`, «El juez»); el contrato no difiere; ves fallar al
juez si das vuelta una comparación tuya; y un revisor sin contexto no encuentra nada que valga reparar.

### Los prototipos

`debate/…` no está en esta rama. Se trae al lado, en un commit fijo:

```bash
git fetch origin debate/futuro-backend && git worktree add ../debate-backend 2e4872c
```

El más cercano es `debate/prototipos/typescript/objeto/`: cargar un round y tres lecturas dentro de un Durable Object. **Arma el JSON con SQL; no copies eso** (`diseno.md`, «Trampas»).

**Tamaño:** S, un archivo de reglas o menos; M, dos o tres; L, más. Son comparaciones entre ellas, no plazos: la etapa 1 da la medida.

## Etapa 0 · requisitos

| | Qué | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `Q1` | La suite acepta `JUEZ_URL`, con reloj, semilla y objeto propio por proceso. Un trabajo de CI la corre contra un uvicorn aparte, en seis partes | `tests/conftest.py`, `tests/chaos/`, `pruebas/juez/`, `pruebas/mudanza/remota.py` | la hora falsa vive en un arranque de pruebas, no en `app/`. Deja escritas dos listas: las pruebas que no aplican al servidor nuevo y las que dan verde sin llamarlo, cada una con lo que la reemplaza | M |
| `Q2` | `openapi.json` guardado y el comparador de contrato | `tests/test_api_docs.py` | actualizarlo tiene que ser un comando | S |
| `Q3` | La copia de las dos bases de Neon, restaurada una vez, y el conteo por tabla | un guion con `pg_dump` | **lo corre Pacha** en su PC. El conteo dice cuántos torneos, atletas y cuentas, sin un solo nombre | S |
| `Q4` | La rama `cloudflare`, con su CI y su `CLAUDE.md`; y el aviso de reglas congeladas en el `CLAUDE.md` de `dev` | `diseno.md` | el CI de hoy solo corre en PR a `main` y `dev`: sumar `cloudflare`. Ahí los PR van a `cloudflare`, no a `dev`. El aviso es un PR aparte de solo documentos a `dev`, a una hora sin uso, porque reinicia Render | S |

Primero la rama de `Q4`; el resto, a la vez.

## Etapa 1 · cimientos

| | Qué | De dónde sale | Cuidado | Depende de | Tamaño |
|---|---|---|---|---|---|
| `P0` | El esqueleto `ts/`: Worker, objeto y Node, `platform.ts`, transacción, errores, migraciones, tipos de la base, la ruta de prueba para la suite, el andamio, `lint` y CI | `diseno.md`, `pruebas/mudanza/`, `pruebas/andamio/`, `pruebas/dos-lados/` | aquí se fijan las reglas para todos: que sea poco código. Lleva la prueba de que una transacción `async` no compila | `Q1`, `Q4` | L |
| `P1` | Quién pregunta: token del equipo, token opcional, Firebase, qué se ve de un `draft` y quién ve inscritos | `auth.py`, `firebase_auth.py`, `access.py`, `team.py` | la firma se revisa en el Worker y el rol en el objeto; la cabecera interna lleva quién es o por qué falló, y se borra si viene de afuera, con su prueba. En las operaciones «opcional», un token inválido da 401; en las «—» se ignora. Uno de Firebase vale como nadie en lo público, y para cargar un round da 403; `status` calculado. CORS y barra final | `P0` | M |
| `P2` | `create_round_score`, `list_categories` y `get_bracket` | `debate/prototipos/typescript/objeto/`, `scoring.py`, `brackets.py`, `categories.py` | trae las reglas de avance de llave que usan `M1` y `A5`. De categorías faltan en el prototipo el token, los torneos en `draft`, el 403 de `has_registrants` y los filtros `grade_group_id`, `gender` y `discipline` | `P1` | M |
| `P3` | Los guiones de mudanza (`cerrar`, `abrir`, `ida`, `compara`, `vuelta`), el estado cerrado del objeto y las rutas `importar`, `volcar`, `vaciar`, `restaurar`, `cerrar` y `abrir` | `pruebas/mudanza/`; `diseno.md`, «Mover los datos» | nace cerrado; importar se niega si hay filas; sin la llave las rutas no existen; `vuelta` acepta también un `.sqlite` y se prueba contra un Postgres cerrado. Cada caso, con su prueba. Que cerrado frene `/account/…` y la alarma lo prueban `I2` e `I3` | `P0` | L |
| `P4` | El login del equipo | `auth.py`, `team.py` | la contraseña se comprueba en el Worker, nunca en el objeto, con el costo de hoy. El tiempo no delata si el usuario existe | `P1` | S |
| `P5` | Publicar `torneos-api-dev` y correr `R1` a `R4`, `R6` y `R7`. Deja un informe | `riesgos.md`, `diseno.md` | necesita el plan de pago, el permiso y los secretos de dev. Los datos entran con `ida` desde una base sembrada con `debate/medidas/sembrar.py`, más un usuario del equipo: sin él `R6` no prueba nada, porque el admin sale de los secretos | `P2`, `P3`, `P4` | M |

## Etapa 2 · portar todo

**Lecturas.** `L1` a `L4` a la vez; `L5`, al final.

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `L1` | 9: salud, clubes, torneos, categoría, inscritos, estructura, áreas | `tournaments.py`, `categories.py`, `clubs.py`, `areas.py`, `registrations.py`, `category_structure.py` | en público, un primer pesaje fallido se ve `pending`; los kilos, nunca | M |
| `L2` | 3: exhibiciones y un combate | `brackets.py`, `exhibition.py` | una exhibición no tiene categoría; `generated_at` sin `Z` | S |
| `L3` | 3: podios, ranking y lista de poomsae | `results.py`, `poomsae.py`, `weigh_in.py` | una sola función de medallas; con cinta. El orden del ranking termina en el nombre del club | M |
| `L4` | 3: cola del área y «mis combates» de atleta y club | `queue.py`, `live_board.py`, `schedule.py` | la hora estimada se calcula al leer; hoy son 102 consultas | M |
| `L5` | 2: `/live` y `/live/stream` | `live_board.py`, `live_stream.py` | vive en el objeto; una escritura avisa a los flujos | M |

**La mesa.** `M1`, `M3` y `M5` a la vez. `M2` espera a `L4`, que trae la hora estimada; `M4`, a `L3` y `L4`; `M6`, a `L3` (quién ganó sin pelear) y a la cola de `M2`.

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `M1` | 4: retiro, deshacerlo, corregir, bitácora | `scoring.py`, `corrections.py`, `brackets.py` | el 400 y el 409 de «faltan los dos atletas» son contrato; el plazo cuenta desde el resultado original | L |
| `M2` | 5: llamar, deshacer, inspección, mover, reordenar | `scoring.py`, `queue.py` | renumerar la cola que deja y la que recibe | M |
| `M3` | 5: puntaje, ausencia y corrección de poomsae | `poomsae.py` | repetir el mismo puntaje da 200; quitar una marca que no está, 204 | M |
| `M4` | 4: premiación y acta | `awards.py`, `results.py` | parte de las medallas de `L3` | M |
| `M5` | 4: pesaje | `weigh_in.py` | el estado del torneo se lee en la misma transacción que escribe | S |
| `M6` | 3: candidatos, crear y borrar exhibición. Trae el sorteo | `exhibition.py`, `brackets.py`, `pruebas/sorteo/` | con cinta; el azar de verdad, de `crypto` | M |

**Administración.** `A3` y `A4` a la vez; `A1`, después de `M2`, porque borrar un área o asignar categorías reparte la cola; `A2` después de `A3`, porque mueve inscripciones; `A5` al final, después de `M6`.

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `A1` | 6: clubes y áreas | `clubs.py`, `areas.py`, `queue.py` | el nombre repetido da 409; al borrar un área se reparten sus combates y se renumera | M |
| `A2` | 6: atletas y categorías donde encajan | `athletes.py`, `eligibility.py`, `text_search.py` | un cambio puede mover o retirar inscripciones en varios torneos | L |
| `A3` | 4: inscripciones | `registrations.py`, `eligibility.py` | hoy hace 325 consultas | M |
| `A4` | 5: crear, editar, estructura, abrir y cerrar | `tournaments.py`, `category_structure.py` | 242 categorías de una vez; lo que sigue correspondiendo conserva su `id`; con `validate_only=true` hoy escribe y deshace: aquí basta con calcular | L |
| `A5` | 2: iniciar y finalizar | `tournaments.py`, `brackets.py`, `queue.py`, `weigh_in.py` | 300 inscritos en 1 s o menos: en ese rato nadie más pasa | L |

**Identidad y correos.** `I2` espera a `A2` y `A3`; `I3`, a `A4`; `I4`, al final.

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `I1` | 4: quién soy y usuarios del equipo; el login ya viene de `P4` | `auth.py`, `team.py` | nombres repetidos sin importar mayúsculas, también con `Ñ`. El hash se calcula en el Worker, con el pedido en dos pasos (`diseno.md`, «Contraseñas») | M |
| `I2` | 13: cuentas, sus atletas e inscripciones, y vincular | `accounts.py`, `athletes.py`, `registrations.py` | lo ajeno es 404; tope de 200 atletas; correo sin verificar, 403. La cuenta se guarda aunque el pedido termine en error. Con el objeto cerrado, todo `/account/…` da 503 | L |
| `I3` | 2 y la alarma: bandeja, correos de cierre y envío | `outbox.py`, `closing_emails.py`, `mailer.py` | la clave de Brevo se tapa en los errores; con Brevo caído se corta en el primero; 300 por día. La alarma se mueve en la misma transacción que el plazo y siempre se vuelve a poner. **Las pruebas de hoy no la miran:** se rehacen con la ruta que hace sonar la alarma y un Brevo fingido. `cerrar` espera el correo en vuelo | L |
| `I4` | `/docs`, contrato propio, 404 y 405 en español | `errors.py`, `api_docs.py` | los tipos de Kike no cambian | S |

**Al cerrar la etapa,** `G1`: quitar el andamio y correr la suite entera, con las carreras, el simulador con 200 semillas, el caos de una hora y el `e2e` de Kike, en Node y en `workerd`; los gemelos y los diez errores a propósito (`igualdad.md`, `debate/prototipos/typescript/dos.py`, `tests/simulation/`). Tamaño L; se puede empezar junto con la mesa.

## Etapa 3 · ensayo

| | Qué | Cuidado | Tamaño |
|---|---|---|---|
| `E1` | `torneos-api` con su configuración, su dirección propia si hay dominio, avisos de `5xx` y de gasto, y publicación por etiqueta | los secretos los pone Pacha, menos `BREVO_API_KEY`, que espera a la noche del cambio | M |
| `E2` | El repaso | no guarda valores | M |
| `E3` | La copia de cada noche: volcar, cifrar, dejar en R2 y borrar a los 30 días; y el guion que la restaura en `entry/node.ts`. Cierra `R9` | si falla deja un error en el registro, y el aviso de errores de Cloudflare (`E1`) le llega a Pacha. El guion sobrevive a `F3` | M |
| `E4` | Los dos ensayos del cambio y uno de la vuelta, `restaurar`, `R4`, `R5`, `R8` y `R10`. Deja la lista de la noche corregida, con la hora de cada paso | datos reales en objetos de ensayo: sin clave de Brevo, y vaciarlos al terminar. Crear `oficial-1` y medirle una lectura contra la misma en `torneos-api-dev`: cerrado no guarda rounds | L |

## Etapa 4 · el cambio

| | Qué | Quién |
|---|---|---|
| `C1` | Solo si hay datos reales en las dos bases: el guion que las junta, ensayado en la etapa 3. Tamaño L | un agente; Pacha mira tres torneos |
| `C2` | La noche del cambio, con la lista de `etapas.md` | Pacha corre los guiones y Kike cambia `API_URL`, con un agente |

## Etapa 6 · cierre

En este orden: `F1`, `F2`, el cambio de Kike, Pacha suspende Render, `F3` y `F4`.

| | Qué | Cuidado | Tamaño |
|---|---|---|---|
| `F1` | La suite deja de importar `app`: lo que lee modelos o constantes pasa a leer tablas o a tenerlas escritas | también `simulation/generator.py`, `chaos/invariants.py`, `chaos/rules.py` y las cintas, que quedan fijas | L |
| `F2` | Imagen de `entry/node.ts` que pasa la suite. Reemplaza a la que construye `scripts/e2e-api.sh` de Kike | esa hoy usa SQLite en un archivo, igual que la nueva; cambian los nombres de las variables. Avisarle antes | S |
| `F3` | Borrar `app/`, Alembic, el `Dockerfile` de Python y los guiones de mudanza. `README`, `CLAUDE.md`, `DECISIONS`, `BACKLOG`, `API` y la skill `release` al día; `reset_data.py` y las direcciones de `seed_demo_api.py` | los guiones de vuelta se borran al final: con ellos se va la última salida rápida | M |
| `F4` | Unir a `dev` y a `main`; última copia de Neon; borrar Neon; cambiar `SECRET_KEY` | **Render suspendido antes de unir.** Unir a `main` y borrar son de Pacha | S |

## Lo que se le pide a cada persona

| Cuándo | Pacha | Kike |
|---|---|---|
| Ahora | contestar las decisiones 1 a 3 de `LEEME.md` | saber que su API va a cambiar de dirección, y nada más |
| Etapa 0 | correr en su PC la copia y el conteo (`Q3`) y guardar la copia | nada |
| Etapa 1 | activar Workers Paid; crear el permiso de publicar Workers, en los secretos de GitHub; y poner en `torneos-api-dev` `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD` y `LLAVE_DE_MUDANZA`, inventados y distintos de los de verdad | si puede, una función en Vercel para `R3` |
| Etapa 2 | nada | cambiar `API_URL` en *Preview* cuando estén las 91 |
| Etapa 3 | activar R2 y sumar ese depósito al permiso; los secretos de producción; la clave de las copias; la dirección propia, si la quiere; la clave de Brevo en dev para `R10`, y quitarla; correr los ensayos en su PC; jugar el torneo de prueba; elegir la noche | un torneo entero en la previa; avisar si ve algo raro |
| Etapa 4 | correr los guiones, poner la clave de Brevo y probar | cambiar `API_URL` en *Production*, y quedarse a mano esa noche. Después, sus dos direcciones fijas: `DEFAULT_API_URL` y `api:types` |
| Etapa 5 | bajar una copia antes y después de cada torneo; correr la vuelta de práctica una vez por semana; al final, quitar la llave de mudanza | avisar si ve algo raro |
| Etapa 6 | suspender Render, unir a `main`, borrar Neon | cambiar su guion `e2e` por la imagen de `F2` |

Los secretos los pone Pacha en los paneles de Cloudflare, Neon y GitHub. Nunca en un chat, un PR ni una tarea.
