# Tareas

Cada una es un PR a `dev` que un agente puede tomar sin saber nada más que este repo.

## Cómo tomar una

1. Lee `CLAUDE.md`, `diseno.md` entero y, de `igualdad.md`, «El juez». Tu tarea dice de qué archivos de Python sale.
2. Porta en este orden: la regla a `rules/` con su cinta, las consultas a `store/`, la entrada y salida a `contract/`, la ruta a `routes/`.
3. **Copia lo que hace el código, no lo que dice un documento.** Si parece un error, anótalo en `docs/BACKLOG.md` y pórtalo igual.
4. No cambies `app/` ni otra tarea en curso, salvo un arreglo que tenga que ir en los dos. `routes/index.ts` es el único archivo que todas tocan: una línea cada una.
5. Junta consultas: ninguna ruta hace una por fila. Es la mejora que se busca y no se ve desde afuera.
6. Deja las rutas **apagadas** en la puerta. Se prenden juntas, con el grupo entero, en un PR aparte.

**Lista cuando:** el juez pasa con tus rutas en TypeScript, en Node y, si escriben, también en `workerd`; el contrato no difiere; ves fallar al
juez si le quitas un bloqueo o das vuelta una comparación tuya; y un revisor sin contexto no encuentra nada que valga reparar.

### Los prototipos

`debate/…` no está en esta rama. Se trae al lado, en un commit fijo:

```bash
git fetch origin debate/futuro-backend && git worktree add ../debate-backend 2e4872c
```

**Tamaño:** S, un archivo de reglas o menos; M, dos o tres; L, más. Son comparaciones entre ellas, no plazos: el piloto da la medida.

## Etapa 0 · en Python

| | Qué | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `Z1` | La suite acepta `JUEZ_URL`, con reloj en `X-Test-Now`, semilla de sorteo en `X-Test-Seed` y limpieza por `TRUNCATE`; `JUEZ_PORTADAS_URL` manda lo portado al piloto. El organizador caótico acepta una dirección de afuera. Un trabajo de CI la corre contra uvicorn, en seis partes | `tests/conftest.py`, `tests/chaos/`, `pruebas/juez/` | la hora falsa vive en un arranque de pruebas, no en `app/`. Las pruebas que tocan piezas internas se marcan `por_dentro` | M |
| `Z2` | Orden fijo en `bracket.matches` (ronda, lugar) y `match.round_scores` (número) | `app/models.py` | es contrato: solo fija lo que ya se esperaba | S |
| `Z3` | argon2 a 19 MiB, 2 vueltas, 1 hilo; al entrar, si el hash es viejo se rehace | `app/services/team.py`, `app/api/auth.py` | el hash falso para usuarios que no existen también cambia, o el tiempo los delata; mientras queden hashes viejos hay una diferencia chica, y son pocos usuarios. El login pasa a escribir: necesita `commit` | S |
| `Z4` | Copia diaria cifrada en R2 y un guion que la restaura | `.github/workflows/` | necesita a Pacha: conexión, depósito y clave. Lo programado solo corre desde `main`: la primera copia y su restauración se hacen a mano, y un PR con solo ese archivo va directo a `main`. Si hay datos reales en `dev`, también se copia. Cierra `R12` | M |
| `Z5` | `openapi.json` guardado y una prueba que avisa si cambia | `tests/test_api_docs.py` | actualizarlo tiene que ser un comando | S |
| `Z6` | 422 en lugar de 500 con un cuerpo que no es UTF-8 y sin `Content-Type` | `app/errors.py` | **[M]** reproducido: `POST /matches/1/rounds` con `0xFF 0xFE`. Primero la prueba | S |
| `Z7` | La foto de `/live` vence al segundo aunque nadie haya escrito por Python | `live_board.py`, `live_stream.py` | **[M]** reproducido: con un cambio hecho por otra conexión, `/live` da `304` con lo viejo. Una foto igual conserva su `ETag` y no manda eventos | S |
| `Z8` | El resumen por torneo, `get_tournament_progress` | `debate/prototipos/copia/corregida/avance.py` | acordar antes nombre y campos con Kike. Sus números tienen que ser los de `bracketStats` de su web: lo prueba un torneo sembrado | S |
| `C1` | Publicar la 0.14.0 y todo lo de arriba (`/release`) | skill `release` | el merge es de Pacha. Migra la base de producción: antes, una copia | S |

`Z1` a `Z8` van a la vez, salvo que `Z2` va antes de creerle a `Z1` en llaves. `C1`, al final.

## Etapa 1 · piloto

| | Qué | De dónde sale | Cuidado | Depende de | Tamaño |
|---|---|---|---|---|---|
| `P0` | El esqueleto `ts/`: entradas de Worker y Node, `platform.ts`, errores, transacción, tipos de la base, `lint` y CI | `diseno.md`, prototipo del debate | aquí se fijan las reglas para todos: que sea poco código. Lleva la prueba de que nada fuera de `entry/worker.ts` conoce a Cloudflare | `Z1` | L |
| `P1` | Quién pregunta: token del equipo, token opcional, Firebase, qué se ve de un `draft` y quién ve inscritos | `auth.py`, `firebase_auth.py`, `access.py`, `team.py` | un token inválido da 401 también en lo público; uno de Firebase ahí se verifica y vale como nadie, y para cargar un round da 403; `status` calculado. CORS y barra final | `P0` | M |
| `P2` | `create_round_score`, del prototipo a la estructura nueva, y `list_categories` | `debate/prototipos/typescript/`, `scoring.py`, `brackets.py`, `categories.py` | trae las reglas de avance de llave que usan `M1` y `A5`. De categorías el prototipo solo da la consulta: faltan el token, los torneos en `draft`, el 403 de `has_registrants` y los filtros `grade_group_id`, `gender` y `discipline` | `P1` | M |
| `P3` | El resumen por torneo, portado de `Z8` | `Z8` | sin token, antes del Pesaje da 403 | `P1`, `Z8` | S |
| `P4` | `ts/sql/role.sql`, publicar el piloto y correr `R1` a `R9`. Deja un informe | `riesgos.md`, `diseno.md` | solo con el sí de Pacha y su acceso. Datos inventados. La ruta de prueba de contraseñas no pasa a `dev` | `P2`, `P3`, `Z3` | M |

## Etapa 2 · la puerta

| | Qué | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `D1` | La puerta: lista de portadas, `RUTAS_A_PYTHON`, `SOLO_LECTURA`, reenvío, `X-Atendio` y registro. Una lista por ambiente | `pruebas/puerta/` | el flujo de `/live/stream` no se junta; el 307 de la barra final no se sigue; Render dormido tarda hasta un minuto y la puerta espera | M |
| `D2` | `dev` en su proyecto de Neon, con su rol; `torneos-api-previa` y `torneos-api-dev`: CI que publica, prueba y deshace; la dirección propia, si hay dominio; y los avisos de `5xx` y de gasto | `diseno.md` | mover la base corta a `dev` unos minutos: se suspende su Render mientras dura la copia, para que nada se escriba en la vieja, y se avisa a Kike. Si `Z4` copiaba `dev`, se le cambia la conexión y se mira una copia nueva. La base vieja queda intacta dos semanas, pero devolver `DATABASE_URL` solo sirve **antes** de abrir otra vez; después perdería lo nuevo, y se arregla adelante. Permiso mínimo: publicar Workers de esa cuenta | M |
| `D3` | Los gemelos y el repaso | `igualdad.md`, `debate/prototipos/typescript/dos.py`, `tests/simulation/` | el repaso no guarda valores | L |

## Etapa 3 · lecturas públicas

`L1` a `L4` a la vez; `L5`, al final.

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `L1` | 9: salud, clubes, torneos, categoría, inscritos, estructura, áreas | `tournaments.py`, `categories.py`, `clubs.py`, `areas.py`, `registrations.py`, `category_structure.py` | en público, un primer pesaje fallido se ve `pending`; los kilos, nunca | M |
| `L2` | 4: llaves, exhibiciones y un combate | `brackets.py`, `exhibition.py` | una exhibición no tiene categoría; `generated_at` sin `Z` | M |
| `L3` | 3: podios, ranking y lista de poomsae | `results.py`, `poomsae.py`, `weigh_in.py` | una sola función de medallas; con cinta. El orden del ranking termina en el nombre del club | M |
| `L4` | 3: cola del área y «mis combates» de atleta y club | `queue.py`, `live_board.py`, `schedule.py` | la hora estimada se calcula al leer; hoy son 102 consultas | M |
| `L5` | 2: `/live` y `/live/stream` | `live_board.py`, `live_stream.py` | sin promesas compartidas entre pedidos. Cierra `R10` | M |

## Etapa 4 · la mesa

A la vez, salvo `M6`, que espera a `L3` (quién ganó sin pelear) y a la cola de `M2`. Se prenden juntas `M1` y `M2`, que escriben los mismos combates; las demás, solas.

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `M1` | 4: retiro, deshacerlo, corregir, bitácora | `scoring.py`, `corrections.py`, `brackets.py` | el 400 y el 409 de «faltan los dos atletas» son contrato; el plazo cuenta desde el resultado original | L |
| `M2` | 5: llamar, deshacer, inspección, mover, reordenar | `scoring.py`, `queue.py` | renumerar la cola que deja y la que recibe | M |
| `M3` | 5: puntaje, ausencia y corrección de poomsae | `poomsae.py` | repetir el mismo puntaje da 200; quitar una marca que no está, 204 | M |
| `M4` | 4: premiación y acta | `awards.py`, `results.py` | parte de las medallas de `L3` | M |
| `M5` | 4: pesaje | `weigh_in.py` | bloquea el torneo aunque escriba la inscripción | S |
| `M6` | 3: candidatos, crear y borrar exhibición. Trae el sorteo | `exhibition.py`, `brackets.py`, `pruebas/sorteo/` | con cinta; el azar de verdad, de `crypto` | M |

## Etapa 5 · administración

`A1`, `A3` y `A4` a la vez; `A2` después de `A3`, porque mueve inscripciones; `A5` al final, después de `M6`.

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `A1` | 6: clubes y áreas | `clubs.py`, `areas.py` | el nombre repetido por dos altas juntas da 409, no 500 | S |
| `A2` | 6: atletas y categorías donde encajan | `athletes.py`, `eligibility.py`, `text_search.py` | varios torneos se bloquean por `id` ascendente; un cambio puede mover o retirar inscripciones | L |
| `A3` | 4: inscripciones | `registrations.py`, `eligibility.py` | hoy hace 325 consultas; el atleta se bloquea al final | M |
| `A4` | 5: crear, editar, estructura, abrir y cerrar | `tournaments.py`, `category_structure.py` | 242 categorías de una vez; lo que sigue correspondiendo conserva su `id` | L |
| `A5` | 2: iniciar y finalizar | `tournaments.py`, `brackets.py`, `queue.py`, `weigh_in.py` | necesita `M6`. Escribir por lotes: 300 inscritos en 3 s o menos | L |

## Etapa 6 · identidad y correos

| | Operaciones | De dónde sale | Cuidado | Tamaño |
|---|---|---|---|---|
| `I1` | 5: login, quién soy y usuarios del equipo | `auth.py`, `team.py` | el login es un formulario; el tiempo no delata si el usuario existe. Cierra `R8` en `dev` | M |
| `I2` | 13: cuentas, sus atletas e inscripciones, y vincular | `accounts.py`, `athletes.py`, `registrations.py` | lo ajeno es 404; tope de 200 atletas con la cuenta bloqueada; correo sin verificar, 403. Reusa `A2` y `A3` | L |
| `I3` | 2 y el vigilante: bandeja, correos de cierre y cron | `outbox.py`, `closing_emails.py`, `mailer.py` | la clave de Brevo se tapa en los errores; con Brevo caído se corta en el primero; 300 por día; espera de 5 s. Pone la nota en abrir, cerrar, cambiar el plazo y reintentar, y la siembra con lo ya abierto. Cierra `R11` | L |
| `I4` | `/docs`, contrato propio, 404 y 405 en español | `errors.py`, `api_docs.py` | `/openapi.json` ya sin Python: los tipos de Kike no cambian | S |

## Etapa 7 · producción

| | Qué | Quién |
|---|---|---|
| `C2` | Publicar con Python lo último de `dev`, pasar los datos reales y apuntar el sitio al Render de producción | Pacha hace el merge a `main` y dice qué datos; Kike cambia `API_URL` |
| `C3` | Crear lo de producción, repaso, nota de cierres y cambio, con la lista de `etapas.md` | Pacha y Kike, con un agente |

**Los datos de `C2`.** Si nada de `dev` es real, no hay nada que pasar. Si algo lo es, un guion lo lleva de una base a la otra con ids nuevos: clubes,
cuentas, atletas, torneos y lo que cuelga de ellos. Lo que ya exista se reconoce por nombre del club, CI y `firebase_uid`. Los usuarios del equipo se crean a
mano. Se ensaya en una copia de producción, se cuentan filas y Pacha mira tres torneos antes de hacerlo de verdad. Ese día se pone `SOLO_LECTURA` en las
dos puertas de `dev` **antes** de la copia final y no se quita hasta que el sitio lea producción: lo que alguien inscriba en el medio se perdería sin aviso. Antes también se suspende
el Render de `dev`, que `SOLO_LECTURA` no frena, y se apaga su vigilante, el de Python y el cron, mientras esos torneos sigan ahí. El guion copia `closing_emails_queued_at`
y la bandeja con su estado: si no, cada familia recibe el correo de cierre dos veces. Tamaño L.

## Etapa 8 · cierre

En este orden: `F1`, `F3`, el cambio de Kike, `F2` y `F4`.

| | Qué | Cuidado | Tamaño |
|---|---|---|---|
| `F1` | Esquema en SQL: una base inicial y archivos que solo agregan | comparar con la de Alembic: mismo volcado del esquema. Las bases que ya existen se marcan como puestas al día. Los aplica el CI antes de publicar, con la conexión del dueño y la aprobación de Pacha | M |
| `F2` | Borrar `app/`, Alembic y el `Dockerfile` de Python. La suite queda como juez por HTTP, sin importar `app` | antes, lo que lee modelos o constantes de `app` pasa a leer tablas o a tenerlas escritas: también `simulation/generator.py`, `chaos/invariants.py` y `chaos/rules.py` | L |
| `F3` | Imagen de `entry/node.ts` que pasa la suite. Reemplaza a la que construye `scripts/e2e-api.sh` de Kike | esa usa SQLite; la nueva pide Postgres. Avisarle antes | M |
| `F4` | `README`, `CLAUDE.md`, `DECISIONS`, `BACKLOG`, `API` y la skill `release` al día; `reset_data.py` en SQL; cambiar `SECRET_KEY`; apagar Render | apagar es de Pacha | S |

## Lo que se le pide a cada persona

| Cuándo | Pacha | Kike |
|---|---|---|
| Ahora | contestar las nueve decisiones de `LEEME.md`, sobre todo si hay un torneo cerca y si algo de `dev` es real | nada |
| Etapa 0 | la clave y la conexión de las copias, un depósito en R2, y el merge a `main` | opinar sobre los campos del resumen y usarlo en sus tres páginas |
| Etapa 1 | activar Workers Paid, crear el proyecto de Neon y dar el permiso de publicar | nada |
| Etapa 2 | los secretos de `dev` y el proyecto nuevo de Neon | cambiar `API_URL`: la puerta previa en *Preview* y, una semana después, la de `dev` en *Production* |
| Etapas 3 a 6 | jugar un torneo de prueba al cerrar la 4; correr el repaso en su PC; crear una cuenta de prueba en Firebase para la 6 | un torneo entero en la previa al cerrar la 5; avisar si ve algo raro. En la 6, sus dos direcciones fijas de Render |
| Etapa 7 | hacer el merge a `main`, los secretos de producción y elegir el día | cambiar `API_URL` dos veces, al Render de producción y al Worker, y quedarse a mano ese día |
| Etapa 8 | apagar Render | cambiar su guion de pruebas `e2e` por la imagen de `F3` |

Los secretos los pone Pacha en los paneles de Cloudflare, Neon y GitHub. Nunca en un chat, un PR ni una tarea.
