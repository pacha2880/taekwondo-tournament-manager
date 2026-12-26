# Diseño

## El camino de un pedido

```
Durante la mudanza                               Al final
teléfono → Vercel → puerta (Worker)              teléfono → Vercel → Worker
                      ├─ ruta portada → TypeScript ─┐                  └→ Hyperdrive → Neon
                      └─ el resto → Render (Python) ┴→ la misma base en Neon
```

El navegador no llama a la API: la llama el servidor de Vercel **[C]**. Por eso importa estar cerca de la base, en Ohio, y no del
teléfono. El Worker se fija ahí con `placement.region = "aws:us-east-2"`; vale solo para `fetch()` del punto de entrada principal, no para lo
programado **[L]** ([placement](https://developers.cloudflare.com/workers/configuration/placement/)).

## Piezas elegidas

| Qué | Con qué | Por qué |
|---|---|---|
| Rutas | Hono 5 con `@hono/zod-openapi` | corre igual en Workers, Node y Lambda, y el contrato sale del código, como hoy |
| Base | Neon, por Hyperdrive **sin caché** | con la caché, una lectura puede venir 60 s vieja y no se entera de lo escrito **[L]** ([caché](https://developers.cloudflare.com/hyperdrive/concepts/query-caching/)) |
| Consultas | `pg` y `kysely`, con los tipos generados desde la base | una columna mal escrita no compila. `kysely-codegen` leyó el esquema de hoy sin tocar nada **[M]** |
| Tokens | `jose` | HS256 del equipo y RS256 de Firebase |
| Contraseñas | `argon2-wasm-edge` | verifica los mismos hashes que Python **[M]**; `node:crypto` no trae argon2 en Workers **[L]** ([crypto](https://developers.cloudflare.com/workers/runtime-apis/nodejs/crypto/)) |
| TypeScript | la 5, igual que Kike | con la 7 no instalan `openapi-typescript` ni `typescript-eslint` **[M]** |
| Publicar | `wrangler` | `cf` salió este mes; `wrangler` sigue siendo válido y tiene más camino hecho. Cambiar después es chico |

**Descartado:** D1 (no puede leer, decidir y escribir bajo un bloqueo), Supabase (hace lo mismo que Neon para esta app) y Durable Objects
(atan a Cloudflare y no hacen falta).

## Dónde vive el código

En este mismo repo, carpeta `ts/`, al lado de `app/`. Un PR puede así portar una ruta y correr el juez de Python en el mismo CI.

```
ts/src/
  entry/worker.ts    fetch y scheduled; el único archivo que conoce a Cloudflare
  entry/node.ts      el mismo programa como servidor común: local, CI y Amazon
  platform.ts        lo que el resto puede pedirle al lugar donde corre
  door.ts            decide si contesta TypeScript o Python
  app.ts             Hono, errores y contrato
  routes/            un archivo por recurso: ruta, permiso, textos de /docs
  rules/             reglas del torneo sin base ni HTTP: entran datos, salen datos
  store/             consultas, bloqueos y transacción
  contract/          entrada y salida, mensajes en español, fechas y enums
```

- **`rules/` es la parte nueva respecto de Python,** donde las reglas leen y escriben la base mientras deciden. Separadas se prueban en
  milisegundos y se comparan con cintas. El prototipo de rounds ya está hecho así (`debate/prototipos/typescript/src/reglas.ts`).
- **`platform.ts`** ofrece cinco cosas: la conexión, los secretos, la hora, «haz esto después de responder» y «despiértame a tal hora».
  Una regla de `lint` prohíbe usar `cloudflare:*` o `env` fuera de `entry/worker.ts`.
- **Las reglas de `CLAUDE.md` valen igual:** sin comentarios (lo revisa el `lint`), código en inglés, textos en español.

## La puerta

- Una lista en el código dice qué operaciones están portadas. La variable `RUTAS_A_PYTHON` devuelve las que nombre.
- Con `SOLO_LECTURA=on`, todo lo que no sea `GET` ni el login responde 503 con un aviso en español. Se usa al pasar los datos de `dev` a producción.
- Reenvía método, ruta, consulta, cabeceras y cuerpo tal cual, sin seguir redirecciones, y pasa el flujo de `/live/stream` sin
  juntarlo.
- Suma `X-Atendio: ts` o `python` a cada respuesta y lo anota en el registro. En el sitio no se ve, porque la API la llama Vercel.
- Es la que anota el próximo cierre después de las rutas que lo mueven, conteste TypeScript o Python.
- Pasa el `openapi.json` de Python hasta la etapa 6. El que genera TypeScript se compara en el CI, pero no se publica antes.
- **[M]** Un boceto de 25 líneas pasó 61 pruebas de API con los rounds en TypeScript y el resto en Python, en Node y en `workerd`, y las 23 de
  carreras (`pruebas/puerta/`).

## Convivencia sobre la misma base

- **El orden de bloqueo no cambia:** primero el torneo, después la fila, y releer. Con varios torneos, por `id` ascendente, y el atleta al
  final. Así Python y TypeScript se esperan entre sí. **[M]** en el debate: dos celulares en cada uno sobre el mismo round, 46 de 46 con
  un solo `201`.
- **Nadie cachea lo que el otro escribe.** La única memoria de Python es la foto de `/live`, que hoy se renueva solo con sus propios `commit`: con un
  round guardado por TypeScript quedaría vieja. `Z7` la hace vencer al segundo, y así `/live` puede volver a Python en cualquier etapa.
- **Conexiones:** Render usa hasta 15 y Hyperdrive se limita a 20. Neon con 0,25 CU acepta unas 105 **[L]**
  ([Neon](https://neon.com/docs/connect/connection-pooling)).
- **Migraciones:** siguen en Alembic y las corre el contenedor de Render al arrancar. Van en un PR propio, antes que el código que las
  usa. Solo agregan, como hoy, así que las dos versiones entienden la base.

## Transacciones

Una escritura es: abrir, bloquear, leer, decidir en `rules/`, escribir, cerrar. Tres reglas que no existían en Python:

1. **Un cliente de `pg` por pedido,** creado adentro. Uno global se queda con conexiones muertas **[L]**
   ([ciclo de vida](https://developers.cloudflare.com/hyperdrive/concepts/connection-lifecycle)).
2. **Un pedido nunca pide una segunda conexión mientras tiene una.** Es lo que atascaba a Python con 58 pedidos.
3. **El rol de la base trae sus límites:** `idle_in_transaction_session_timeout` de 10 s, `lock_timeout` de 5 s y `statement_timeout` de 15 s,
   puestos una vez con `ALTER ROLE`. Hyperdrive limpia lo que se fije en la sesión **[L]**, pero no lo del rol **[S, lo prueba `R2`]**. Es la
   red por si un Worker muere con el torneo bloqueado.

**El rol** se llama `torneos_api`: lee y escribe filas, y no crea ni borra tablas. Lo crea `ts/sql/role.sql` una vez por base, con esos límites y con
`ALTER DEFAULT PRIVILEGES`, para que también alcance a las tablas que Alembic cree después. Hyperdrive se conecta con él por la dirección
**directa** de Neon, sin `-pooler` **[L]**
([Neon y Hyperdrive](https://developers.cloudflare.com/hyperdrive/examples/connect-to-postgres/postgres-database-providers/neon/)).

**Si el bloqueo no llega en 5 s,** se responde `503` con «Hay otro cambio en curso en este torneo; intenta de nuevo». Hoy Python espera sin
límite. Es la única respuesta nueva, y la web ya muestra el `detail` de cualquier error.

Los tres `await` que más daño hacen si se olvidan son los de adentro de una transacción. El compilador no los ve; el `lint`
`no-floating-promises` es obligatorio.

## Trampas al portar

Cada una daría una diferencia silenciosa. Las comprobé en el código o en la base.

| Trampa | Qué hacer |
|---|---|
| La base guarda los enums con el **nombre** (`IN_PROGRESS`) y la API publica el **valor** (`in_progress`). `poomsae_absence` es texto, no enum, pero también guarda el nombre | un solo mapa en `contract/` |
| `pg` convierte fechas a la zona de la máquina y pierde los microsegundos | leer `timestamp` y `date` como texto y escribir el formato de hoy: `…:00Z` sin fracción, `.123456Z` con ella |
| `generated_at` sale **sin** `Z`; las demás, con ella | respetarlo: es contrato |
| `numeric` y `count(*)` llegan como texto | convertir en `store/` |
| Python escribe `40.0` y JavaScript `40` | es el mismo número en JSON: el juez compara valores, no bytes |
| Siete columnas tienen su valor inicial **solo en Python**: `tournaments.status`, `categories.discipline` y `rounds_to_win`, `brackets.generated_at`, `matches.status`, `round_scores.red_points` y `blue_points` | escribirlas siempre; los tipos generados lo exigen |
| Ninguna clave foránea borra en cascada: lo hace SQLAlchemy | borrar los hijos primero, en la misma transacción |
| `tournament.status` se calcula con la hora | una función en `rules/`; jamás leer `status` directo |
| El orden al rechazar: JSON roto (422), después token (401), después rol (403), después formato (422) | el prototipo ya lo hace |
| La entrada acepta de más: `"5"` como entero, `yes` como booleano, espacios alrededor | seguir `entrada.ts` del [prototipo](piezas.md#los-prototipos), que lee enteros, y escribir igual el de booleanos; no `z.number()` |
| El login es un formulario, no JSON | `parseBody` |
| Los `401` llevan `WWW-Authenticate: Bearer` | en `Fault` |
| La búsqueda ignora tildes y mayúsculas en el código, no en SQL | `normalize("NFD")`; el juez tiene los casos |
| Empates de poomsae a 4 decimales, pesos a 1 | comparar enteros, no decimales |
| Listas sin orden escrito | `Z2` lo fija en Python antes de comparar |

**Diferencias aceptadas,** que no se persiguen: el texto y la posición exacta en un JSON roto, números fuera de rango que ya daban 422 y
la lista `Allow` de un 405, que hoy está incompleta. Una más solo entra a esta lista con el sí de Pacha.

## Las piezas que no son rutas

| Pieza | Hoy | Queda |
|---|---|---|
| Sorteo | `random.Random()` en `brackets.py` | `rules/draw.ts`, con `crypto.getRandomValues`. **[M]** Ya portado como prueba: 20.000 sorteos iguales |
| Poomsae, medallas, podio y ranking | `poomsae.py`, `results.py`, `awards.py` | `rules/`; una sola función de medallas, como hoy |
| Token del equipo | `auth.py`, HS256, 8 h, 30 s de margen | igual, con la misma `SECRET_KEY`: un token sirve en los dos lados |
| Roles e `is_active` | se leen en cada pedido | igual, en la misma consulta |
| Admin del `.env` | compara usuario y clave en tiempo constante | secretos del Worker y `timingSafeEqual` |
| Token de Firebase | claves de Google en memoria, una hora, una bajada por minuto | igual, por isolate. Sin claves, 503 |
| Contraseñas | argon2 de 64 MiB | 19 MiB, 2 vueltas |
| Límite de 12 pedidos | `database.py` | lo reemplaza el tope de Hyperdrive |
| Correos | `outbox.py`, `mailer.py` | igual, con `FOR UPDATE SKIP LOCKED`, pero esperando a Brevo **5 s** y no 10: se le habla con la fila bloqueada, y si la base corta antes, un correo ya enviado quedaría pendiente y saldría dos veces |
| Vigilante | bucle de un minuto dentro del proceso | un cron (abajo) |
| Errores en español | `errors.py` | `contract/messages.ts`: por tipo de error, con los mismos `type`, `loc` y `ctx` |
| `/docs`, `/openapi.json`, `/redoc` y `/` | FastAPI | Swagger UI sobre el contrato generado; `/` redirige a `/docs` |
| Barra final (`/clubs/` → `/clubs`, 307) y CORS | Starlette | una función cada uno |
| Versión en `/health` | `app/version.py` | el mismo número, copiado al publicar desde un solo archivo |
| Revisión de configuración al arrancar | `config.py` | al primer pedido, y antes de publicar en el CI |
| Migraciones | Alembic, 18 | Alembic hasta la etapa 8; después, SQL |
| Datos de prueba | `seed_demo_api.py` habla por HTTP | sirve sin cambios. `reset_data.py` usa los modelos: se rehace en la etapa 8 |
| Pruebas, simulador y caos | pytest | siguen en Python, por HTTP. Lo que probaba piezas internas se reescribe en `ts/` |

## Contraseñas

argon2 reserva hoy 64 MiB por intento y el Worker tiene 128 en total: dos logins juntos pueden pasarse. Con 19 MiB y 2 vueltas, el mínimo que
[recomienda OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) **[L]**, entran varios.

| Verificar una contraseña **[M]** | Python | `workerd` |
|---|---|---|
| Hoy: 64 MiB, 3 vueltas | 51 ms | 307 ms |
| Propuesto: 19 MiB, 2 vueltas | 27 ms | 79 ms |
| `scrypt` nativo, 16 MiB, 5 en paralelo | – | 200 ms |

Se hace en Python en la etapa 0: el hash se rehace al entrar. Quien no entre antes de la etapa 6 igual puede entrar después, solo que
más lento.

## Pantalla en vivo

Hoy la versión, la foto y el sondeo viven en la memoria del único proceso. En Workers hay muchos isolates y ninguno ve al otro.

- **La foto** se arma con pocas consultas (hoy, 92) y cada isolate la guarda un segundo. Quien la encuentra vencida la rehace; mientras
  tanto, los demás reciben la anterior. Nunca se comparte una promesa entre pedidos: Workers no lo permite.
- **El flujo** pide esa foto cada segundo, compara con lo último que mandó y envía `snapshot` o `area`, con las funciones de hoy. El aviso
  llega en hasta un segundo, contra 0,2 de hoy; la mesa carga un round al terminarlo, así que no se nota.
- **Tope de CPU:** un flujo de media hora rehace hasta 1.800 fotos, unos 18 s de CPU, y el tope de fábrica es 30 por pedido. Subir `limits.cpu_ms` a dos
  minutos.
- **Costo:** 4 isolates, 10 horas, 10 ms cada foto: 1,4 millones de ms de CPU, de los 30 incluidos.
- El frontend de Kike todavía no usa `/live` **[C]**. Si `R10` falla, el flujo puede quedarse para el final sin frenar nada.
- Si algún día hacen falta miles de pantallas, un Durable Object entra detrás de `platform.ts`.

## Correos y vigilante

`/docs` promete el correo «como mucho un minuto» después del cierre. Consultar la base cada minuto la tendría siempre despierta y
agotaría Neon gratis hacia el día 17.

1. Al abrir o cerrar inscripciones, mover el plazo o reintentar la bandeja, y **después del `commit`**, se anota en KV cuándo es el próximo
   cierre. Cerrar a mano anota «ahora».
2. Un cron de un minuto lee esa nota. Solo si ya pasó, toca la base y envía. Lo hace siempre el cron, que tiene 15 minutos: lo que sigue
   después de responder un pedido se corta a los 30 s **[L]** ([límites](https://developers.cloudflare.com/workers/platform/limits/)).
3. Si quedan correos pendientes, la nota se corre al minuto siguiente.
4. Cada seis horas revisa la base de todos modos, por si la nota se perdió.

KV puede tardar hasta un minuto en mostrar lo recién escrito **[S]**: el correo de un cierre a mano podría salir a los dos minutos. `R11` lo mide.
Las notas empiezan con `I3`; hasta entonces trabaja el vigilante de Python.

El cron corre en cualquier lugar, así que llama al propio Worker por un *service binding* para ejecutarse cerca de la base **[L]**. En Amazon
son EventBridge y un parámetro guardado.

## Ambientes, CI y despliegue

| Ambiente | Worker | Base | Quién lo usa |
|---|---|---|---|
| Local y CI | Node y `workerd` | Postgres 16 | nosotros |
| Piloto, hasta la etapa 6 | `torneos-api-piloto` | proyecto aparte de Neon, inventado; la base se llama `piloto_test`, para que la suite acepte limpiarla | nosotros |
| Previa | `torneos-api-previa` | la misma que `dev` | las vistas previas de Kike |
| Dev | `torneos-api-dev` | la de `dev`, en su propio proyecto | Kike y, hasta la etapa 7, **el sitio publicado** |
| Producción | `torneos-api` | la de producción | el sitio publicado, desde la etapa 7 |

**CI en cada PR,** además de lo de hoy:

1. `ts`: tipos, `lint`, pruebas de `rules/` con sus cintas.
2. `juez`: Postgres, uvicorn y la puerta; la suite en seis partes a la vez, sobre Node.
3. `juez-workerd`: carreras, mesa y login sobre `workerd`.
4. `contrato`: el `openapi.json` de las rutas portadas contra el de Python, y los tipos de Kike generados de los dos sin diferencias.

**Al unir a `dev`:** con el CI en verde se publica y se piden diez rutas de prueba. Si una falla, vuelve sola a la versión anterior.
**Al unir a `main`:** lo mismo en producción, solo Pacha. **Apagado hasta `C3`** con una variable de GitHub: antes no hay dónde publicar.

Volver a una versión anterior es `wrangler rollback`, hasta cien versiones atrás **[L]**
([rollback](https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/)). No deshace datos.

## Secretos

| Secreto | Dónde | Quién lo pone |
|---|---|---|
| `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `BREVO_API_KEY` | Worker, por ambiente. **Los mismos valores que Render** mientras convivan | Pacha |
| `FIREBASE_PROJECT_ID`, `MAIL_FROM`, `ORGANIZER_EMAIL`, `CORS_ORIGINS`, `APP_ENV` | configuración del Worker | el repo |
| Conexión a Neon | dentro de Hyperdrive; el Worker no la ve | Pacha |
| Permiso para publicar, solo de Workers | GitHub Actions | Pacha |
| Copias: conexión **de solo lectura** a producción, otra a `dev` si guarda algo real, y permiso de escribir en ese único depósito de R2 | GitHub Actions | Pacha |
| Para el repaso: conexión de solo lectura y un token de admin | se corre en la PC de Pacha, con su `.env`; no van a GitHub | Pacha |
| Clave pública de las copias | el repo | Pacha genera el par y guarda la privada |
| Migraciones desde la etapa 8: conexión del dueño de las tablas | GitHub Actions, en un ambiente que pide la aprobación de Pacha | Pacha |

**Tres llaves de prueba, solo con `APP_ENV=test` o `piloto`:** el reloj falso del juez (`X-Test-Now`), la semilla del sorteo (`X-Test-Seed`) y una clave
pública de Firebase inventada (`FIREBASE_TEST_JWK`). Con `staging` o `production` el Worker responde 500 a todo si alguna está puesta, y el CI no lo publica: la última dejaría
entrar a cualquiera como otra cuenta.

## Observabilidad

- Registro propio en una línea por pedido: operación, código, milisegundos, consultas, quién atendió y un identificador. **Nunca** cuerpo,
  nombre, CI ni correo.
- **Apagar los registros automáticos** (`invocation_logs: false`): guardan la dirección completa con su consulta **[L]**
  ([registros](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)), y `GET /athletes?q=` lleva nombres y CI de menores.
- Un aviso por correo si hay `5xx` y otro por gasto. **Sin tope de gasto:** al llegar a él, Cloudflare apaga los Workers de toda la cuenta **[L]**
  ([gasto](https://developers.cloudflare.com/billing/manage/spend-management/)), y sería justo un día de torneo. Los crea `D2`.
- Incluye 50 GB al mes y 7 días guardados **[L]**.

## Copias

Neon gratis solo vuelve 6 horas atrás **[L]** ([precios](https://neon.com/pricing)). Un trabajo diario de GitHub Actions vuelca la base, la cifra
con la clave pública y la guarda en R2, privada, treinta días. El repo es público: el trabajo no imprime ni adjunta nada. GitHub corre lo programado
solo desde `main` y lo apaga tras 60 días sin actividad, así que también avisa si falta la copia del día. Una vez al mes se restaura en una base vacía y se cuentan las filas.
La clave privada no está en GitHub ni en Cloudflare: si se pierde, las copias no sirven.

## Costos al mes

| | Hoy | Durante | Después |
|---|---|---|---|
| Servidor | Render gratis, que se duerme; 7 USD con torneo | 5 de Workers, más lo de Render | 5 |
| Base | 0 | 0 | 0 si duerme; si no, unos 19 por base |
| Correos, copias, registros | 0 | 0 | 0 |
| **Total** | **0 a 7** | **5 a 12** | **5**; 24 si no duerme la de producción, 43 si tampoco la de `dev` |

**Un día de torneo,** diez páginas por segundo durante diez horas: con las 61 llamadas de hoy por página son 22 millones de pedidos y unos 5
USD extra; con el resumen, cerca de 1,5 millones, dentro de lo incluido. Cuenta con 5 ms de CPU por pedido **[S]** y los
[precios de hoy](https://developers.cloudflare.com/workers/platform/pricing/) **[L]**.

## Salida a Amazon

| Pieza | En Cloudflare | En Amazon |
|---|---|---|
| Servidor | `entry/worker.ts` | `entry/node.ts` en un contenedor, con ECS Express Mode |
| Conexiones | Hyperdrive | el pool de `pg` |
| Base | Neon | la misma Neon, que ya corre en AWS, o RDS restaurando una copia |
| Cron | Cron Trigger | EventBridge |
| Nota del próximo cierre | KV | un parámetro de SSM |
| Secretos, registros, copias | los del Worker, Logs, R2 | Secrets Manager, CloudWatch, S3 |

- **Contenedor antes que Lambda:** conserva su pool de conexiones y no cobra por cada pantalla abierta. Lambda también sirve: Hono
  [corre ahí](https://hono.dev/getting-started/aws-lambda), y su tope es de 30 minutos ([cuotas](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html)) **[L]**,
  justo lo que dura `/live/stream`. Si vale también para respuestas en flujo no lo comprobé.
- **La salida se prueba en cada PR,** porque el CI corre la suite sobre `entry/node.ts`. No hace falta una cuenta de Amazon hasta el día
  que se quiera ir.
- Con dirección propia, el cambio es de DNS y Kike no toca nada. Sin ella, además de `API_URL` hay direcciones fijas que cambiar: `DEFAULT_API_URL` y
  `api:types` en su repo; `scripts/seed_demo_api.py`, `README.md` y `docs/API.md` en este.
- Hoy el Docker de Python ya se puede llevar a Amazon. Esta mudanza no lo mejora: solo cuida no perderlo.
