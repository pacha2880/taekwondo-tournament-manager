# Diseño

## El camino de un pedido

```
teléfono → Vercel → Worker  ──────────────→  Durable Object «oficial»
                    firma del token,          reglas, consultas y los datos,
                    contraseñas, copias       en SQLite, de a un pedido
```

- **El Worker** no guarda nada. Verifica la firma del token o la contraseña, que es lo que gasta cálculo, y pasa el pedido al objeto con una cabecera interna: quién es, **o por qué
  falló su token**. No responde el 401 por su cuenta, porque depende de la ruta: un JSON roto va antes, y las operaciones con «—» en `inventario.md` ignoran el token aunque sea malo.
  **Borra esa cabecera si viene de afuera:** si no, cualquiera entra como admin.
- **El objeto** corre la aplicación entera (Hono, validación, reglas y SQL) al lado de sus datos. Mientras un pedido lee, decide y guarda, ningún otro entra, así
  que los bloqueos de hoy (`SELECT … FOR UPDATE`) desaparecen: los reemplaza la regla de «Transacciones».
- El navegador no llama a la API: la llama el servidor de Vercel, por defecto en Washington **[C, L]**. El objeto se crea en la jurisdicción `us` y no se mueve más **[L]**
  ([ubicación](https://developers.cloudflare.com/durable-objects/reference/data-location/)). La jurisdicción asegura el país, no la costa: antes de cargarle datos se mide (`R3`) y, si quedó lejos, se
  usa otro nombre. Borrar y volver a crear con el mismo nombre no lo mueve: es el mismo objeto.

## Piezas elegidas

| Qué | Con qué | Por qué |
|---|---|---|
| Rutas y contrato | Hono 5 con `@hono/zod-openapi` | el contrato sale del código, como hoy; corre también en Node |
| Base | un Durable Object con SQLite | `LEEME.md`, «Por qué un Durable Object y no D1» |
| Consultas | `kysely`, solo para escribir SQL con tipos; lo ejecuta `storage.sql.exec` | una columna mal escrita no compila. **[M]** Compila y corre así, sin ninguna espera en el medio |
| Tokens | `jose` | HS256 del equipo y RS256 de Firebase |
| Contraseñas | `argon2-wasm-edge` | verifica los hashes de hoy **[M]**; `node:crypto` no trae argon2 en Workers **[L]** |
| TypeScript | la 5, igual que Kike | con la 7 no instalan `openapi-typescript` ni `typescript-eslint` **[M]** |
| Publicar | `wrangler` | `cf` salió este mes; solo hace falta para bajar el archivo de la base |

**El lenguaje es un supuesto.** Si Pacha prefiere otro, cambia este archivo y casi nada de las etapas.

## Dónde vive el código

En este repo, rama `cloudflare`, carpeta `ts/`, al lado de `app/`, que queda para comparar.

```
ts/src/
  entry/worker.ts    identidad, contraseñas y copia diaria
  entry/object.ts    el Durable Object: migra el esquema, atiende, alarma, volcar e importar
  entry/node.ts      los dos juntos sobre un archivo SQLite: local, CI, el e2e de Kike y Amazon
  platform.ts        lo que el resto puede pedirle al lugar: SQL, transacción, hora, secretos, alarma
  app.ts             Hono, errores y contrato
  routes/            un archivo por recurso: ruta, permiso, textos de /docs
  rules/             reglas del torneo sin base ni HTTP: entran datos, salen datos
  store/             consultas
  contract/          entrada y salida, mensajes en español, fechas y enums
  schema/            0001.sql, 0002.sql…
```

- **`rules/` aparte** se prueba en milisegundos y se compara con cintas (`igualdad.md`).
- Una regla de `lint` prohíbe `cloudflare:*` y `env` fuera de `entry/`. Las reglas de `CLAUDE.md` valen igual: sin comentarios, código en inglés, textos en español.

## La base

**El esquema sale de los modelos de hoy.** `pruebas/mudanza/esquema.py` lo genera desde `app/models.py` y es el punto de partida de `schema/0001.sql`:

| En Postgres | En SQLite |
|---|---|
| `ENUM` | texto con `CHECK` y la lista de nombres |
| `VARCHAR(n)` | texto con `CHECK` del largo: SQLite no lo controla solo |
| `TIMESTAMP`, `DATE` | texto `2026-12-27 21:13:52.000000` y `2026-12-27`, con `CHECK` del formato |
| `BOOLEAN` | 0 o 1, con `CHECK` |
| `NUMERIC(6,4)` y `FLOAT` | `REAL` |
| `SERIAL` | `INTEGER PRIMARY KEY AUTOINCREMENT`; sin esa palabra, SQLite vuelve a usar el id de una fila borrada |

- Las tablas son `STRICT`: un texto en una columna de número da error en lugar de guardarse.
- Los formatos son los que SQLAlchemy ya usa con SQLite. Por eso las pruebas de hoy leen y escriben la base nueva sin traducir nada **[M]**.
- **Claves foráneas inmediatas, nunca diferidas.** **[M]** Con claves diferidas, un dato mal enlazado no da un error: Cloudflare reinicia el objeto entero. Con inmediatas, falla esa orden
  y se deshace la transacción. Solo al importar o vaciar se usa `pragma defer_foreign_keys = on`.
- **Migraciones:** el objeto guarda en una tabla qué archivos de `schema/` ya corrió y aplica los que faltan al arrancar, antes de atender, cada uno en una transacción. Solo agregan. Antes
  de aplicar anota el punto de restauración. Sumar un valor a un `CHECK` obliga a rehacer esa tabla, y el orden
  importa: con `defer_foreign_keys = on`, copiar las filas a una temporal, borrar la vieja, crear la nueva **con el nombre de siempre**, reponer las filas y su contador en `sqlite_sequence`, y borrar la temporal. Crear
  una con otro nombre y renombrarla falla si otra tabla la referencia, y reinicia el objeto en cada arranque **[M]**.

## Transacciones

Una escritura es: leer, decidir en `rules/`, escribir. Todo dentro de `transactionSync`, que deshace si algo falla **[L]**
([API](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/)).

1. **Ningún `await` entre leer y escribir.** Es lo que reemplaza a los bloqueos: en un `await` puede entrar otro pedido. El debate vio que TypeScript deja pasar una función `async` ahí
   y que se guarda a medias; dos líneas de tipos hacen que no compile **[M]**. `platform.ts` las trae puestas.
2. **Nada lento adentro del objeto:** ni contraseñas ni esperas a otro servicio con datos a medio escribir. Mientras el objeto calcula, nadie más avanza.
3. **Dos cosas hoy se guardan aparte, aunque el pedido falle después:** la cuenta que se crea o actualiza al entrar con Firebase (`require_account`) y cada correo enviado. Van en su propia transacción.
4. **Lo que hoy relee tras un choque** (`flush_or_raise_what_was_taken_meanwhile`) se vuelve una pregunta antes de escribir: no hay nadie más.

## Trampas al portar

Cada una daría una diferencia silenciosa. Comprobadas en el código o en la base.

| Trampa | Qué hacer |
|---|---|
| Un máximo de **100 datos por consulta** **[L, M]**; un torneo tiene 242 categorías y hoy se piden por lista de ids | pasar la lista como un solo JSON: `in (select value from json_each(?))` |
| `lower()` de SQLite no toca `Ñ` ni tildes **[M]**; se usa para nombres de usuario repetidos | comparar en TypeScript con `toLowerCase()` |
| Armar JSON con SQL sale distinto según la versión de SQLite **[M]**: en Node, una lista anidada llegó como texto | leer filas y armar la respuesta en TypeScript |
| La base guarda los enums con el **nombre** (`IN_PROGRESS`) y la API publica el **valor** (`in_progress`). `poomsae_absence` también guarda el nombre | un solo mapa en `contract/` |
| La hora se escribe con espacio y seis decimales, no como sale de `toISOString()` | una función en `platform.ts`; el `CHECK` frena el resto **[M]** |
| La API publica las horas como `…:00Z` sin fracción o `.123456Z` con ella, y `generated_at` sale **sin** `Z` | respetarlo: es contrato |
| Python escribe `40.0` y JavaScript `40` | es el mismo número en JSON: el juez compara valores, no bytes |
| Siete columnas tienen su valor inicial **solo en Python**: `tournaments.status`, `categories.discipline` y `rounds_to_win`, `brackets.generated_at`, `matches.status`, `round_scores.red_points` y `blue_points` | escribirlas siempre |
| Ninguna clave foránea borra en cascada: lo hace SQLAlchemy | borrar los hijos primero, en la misma transacción |
| `tournament.status` se calcula con la hora | una función en `rules/`; jamás leer `status` directo |
| El orden al rechazar: JSON roto (422), después token (401), después rol (403), después formato (422) | el prototipo ya lo hace |
| La entrada acepta de más: `"5"` como entero, `yes` como booleano, espacios alrededor | seguir `entrada.ts` del [prototipo](piezas.md#los-prototipos), que lee enteros, y escribir igual el de booleanos; no `z.number()` |
| El login es un formulario, no JSON; los `401` llevan `WWW-Authenticate: Bearer` | `parseBody`; en `Fault` |
| La búsqueda ignora tildes y mayúsculas en el código, no en SQL | `normalize("NFD")`; el juez tiene los casos |
| Empates de poomsae a 4 decimales, pesos a 1 | comparar enteros, no decimales |
| Listas sin orden escrito: los combates de una llave y sus rounds | fijar por ronda y lugar, y por número; el comparador ignora el orden de Python solo ahí |

**Diferencias aceptadas,** que no se persiguen: el texto y la posición exacta en un JSON roto, números fuera de rango que ya daban 422, la lista `Allow` de un 405 y un 422 donde hoy un cuerpo que no es
texto da 500. Una más solo entra a esta lista con el sí de Pacha.

## Las piezas que no son rutas

| Pieza | Hoy | Queda |
|---|---|---|
| Sorteo | `random.Random()` en `brackets.py` | `rules/draw.ts`, con `crypto.getRandomValues`. **[M]** Ya portado como prueba: 20.000 sorteos iguales |
| Poomsae, medallas, podio y ranking | `poomsae.py`, `results.py`, `awards.py` | `rules/`; una sola función de medallas, como hoy |
| Token del equipo | `auth.py`, HS256, 8 h, 30 s de margen | igual, en el Worker, con la misma `SECRET_KEY`: nadie pierde la sesión al cambiar |
| Roles e `is_active` | se leen en cada pedido | igual, en el objeto |
| Admin del `.env` | compara usuario y clave en tiempo constante | secretos del Worker y `timingSafeEqual` |
| Token de Firebase | claves de Google en memoria, una hora, una bajada por minuto | igual, en el Worker. Sin claves, 503 |
| Límite de 12 pedidos con sesión | `database.py` | sobra: no hay conexiones |
| Errores en español | `errors.py` | `contract/messages.ts`: por tipo de error, con los mismos `type`, `loc` y `ctx` |
| `/docs`, `/openapi.json`, `/redoc` y `/` | FastAPI | Swagger UI sobre el contrato generado; `/` redirige a `/docs` |
| Barra final (`/clubs/` → `/clubs`, 307) y CORS | Starlette | una función cada uno |
| Versión en `/health` | `app/version.py` | el mismo número, copiado al publicar desde un solo archivo |
| Datos de prueba | `seed_demo_api.py` habla por HTTP | sirve sin cambios. `reset_data.py` se rehace en la etapa 6 |

## Contraseñas

Se calculan **en el Worker, nunca en el objeto**: 0,3 s ahí frenarían a todas las mesas.

- **Entrar:** el Worker pide al objeto el hash del usuario, lo comprueba y arma el token. Si el usuario no existe, comprueba uno falso con el mismo costo, como hoy.
- **Crear un usuario o cambiarle la contraseña:** el pedido va dos veces al objeto. La primera revisa todo (rol, formato, nombre repetido) y contesta «falta el hash»; el Worker lo calcula y lo manda de nuevo; la segunda
  revisa otra vez y guarda. Nada espera en el medio de una escritura.
- **El costo no se toca:** 64 MiB y 3 vueltas, como hoy. **[M]** En `workerd` son 307 ms, y va de a una por vez porque el cálculo no suelta el hilo. La duda es la memoria: un Worker tiene 128 MB. Si `R6` falla, se
  baja a 19 MiB y 2 vueltas (79 ms, el mínimo que [recomienda OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) **[L]**) y el equipo, que son pocos, estrena contraseña el día del cambio.

## Pantalla en vivo

Más simple que hoy: todo pasa por el mismo objeto, así que él sabe cuándo algo cambió. Tras cada escritura sube la versión; la foto se arma como mucho una vez por segundo y se manda a los flujos
abiertos. **[M]** En el debate, 500 pantallas abiertas y 100 páginas por segundo dejaron el guardado en 32 ms. El flujo se corta a los 30 minutos y cuando se publica una versión nueva; el cliente ya sabe reconectar.

## Correos y vigilante

El bucle de un minuto pasa a ser **la alarma del objeto**: suena en el próximo cierre de inscripciones o, si quedan correos pendientes, al minuto siguiente. Se vuelve a poner dentro de la misma
transacción que mueve un plazo, así no queda una sin la otra. Una alarma puede sonar dos veces **[L]**: `closing_emails_queued_at` ya evita el doble. Y si
falla varias veces seguidas, Cloudflare deja de llamarla: por eso atrapa cualquier error, lo registra y **siempre se vuelve a poner**, al menos un minuto adelante. También se pone al arrancar el objeto, si falta.

Mandar un correo es una espera, y en ella puede entrar otro pedido. El objeto anota en memoria qué correos está enviando y no los toma dos veces. Eso reemplaza a `SKIP LOCKED`. La
espera a Brevo queda en 10 s, como hoy.

## Mover los datos

**[M]** Los guiones están en `pruebas/mudanza/` y ya hicieron el viaje completo. Usan los modelos de Python, por eso se corren antes de borrar `app/`, y la conexión
**directa** de Neon, sin `-pooler`.

1. **`cerrar.sql`** deja la base de Neon en solo lectura y corta las conexiones abiertas. **[M]** Con la app de hoy andando: las lecturas y el login de admin siguen en 200, las escrituras dan 500 y no cambian nada, y
   el vigilante no manda ni un correo. `abrir.sql` hace lo inverso.
2. **`ida`:** Postgres → archivo SQLite → objeto, en una transacción. Copia también los contadores, para que los ids sigan donde estaban.
3. **`compara`:** vuelca el objeto, lo carga en un Postgres local creado con `alembic upgrade head` y compara cada fila como texto contra Neon.
4. **`vuelta`:** el objeto, o un archivo `.sqlite` si el objeto no contesta → Neon, con la misma comparación. Neon sigue cerrado para todos menos para esa conexión, así Render no se despierta a medias **[M]**.

**El objeto sabe si está cerrado.** Es un dato suyo, no una variable: cambiarlo no publica nada. En producción **nace cerrado**; en pruebas y en `torneos-api-dev`, abierto. Cerrado quiere decir:

- toda escritura responde 503 con «Estamos mudando el sistema; vuelve a intentar en unos minutos», y también todo `/account/…`, que al leer guarda la cuenta. El login sigue;
- la alarma no hace nada, así no sale un correo después de volcar. Al abrir se pone la que toca. `cerrar` espera a que termine el correo que esté
  saliendo: si no, se volcaría como pendiente y Render lo mandaría otra vez;
- importar y vaciar solo se permiten cerrado, e importar, solo si no hay filas.

**La llave.** `importar`, `volcar`, `vaciar`, `restaurar`, `cerrar` y `abrir` son rutas que existen solo si el Worker tiene el secreto `LLAVE_DE_MUDANZA`, y la piden. Reciben el nombre del objeto, así se vacía un ensayo sin publicar nada. Quien la tenga puede leer todo: es larga, al azar, vive solo en
el Worker y en la PC de Pacha, cada uso queda registrado, y se quita al terminar la etapa 5. Las rutas se quedan en el código: si un día hay
que restaurar, Pacha pone el secreto de nuevo, las usa y lo quita. `torneos-api-dev` tiene otra llave, desde la etapa 1: con ella se le carga una base sembrada.

**Qué base se muda** (decisión 2):

- **`dev`:** es lo descrito.
- **Producción** (0.10.0): esa noche se cierran **las dos** bases, porque el sitio guarda en `dev`; con producción ya cerrada se saca su copia, se restaura en un Postgres local, se le corre `alembic upgrade head` y se muda desde ahí. Lo que haya en `dev` se
  descarta: es lo que Pacha habrá dicho. El repaso se hace contra un Python local sobre la copia, no contra Render. La vuelta carga en la base de `dev`, que ya tiene ese esquema, después de guardarle una copia.
- **Las dos:** una se suma a la otra con ids nuevos: clubes por nombre, atletas por CI, cuentas por `firebase_uid`. Se ensaya, se cuentan filas y Pacha mira tres torneos.
- **Ninguna:** el objeto empieza vacío; después de abrir, Pacha crea los usuarios del equipo. No hay nada que comparar.

## Ambientes, CI y despliegue

| Ambiente | Worker | Datos | Quién lo usa |
|---|---|---|---|
| Local y CI | Node y `workerd` | inventados; un objeto por proceso de pruebas | nosotros |
| Dev | `torneos-api-dev` | inventados | nosotros y las previas de Kike |
| Producción | `torneos-api`; la variable `BASE` dice qué objeto usa: `ensayo-1`, `ensayo-2` u `oficial-1` | copias en el ensayo; después, los de verdad | el sitio publicado, desde la etapa 4 |

**CI en cada PR a `cloudflare`:** tipos, `lint` y cintas; la suite en seis partes a la vez contra Node; las carreras, la mesa y el login contra `workerd`; el contrato y los tipos de Kike sin diferencias.

**Publicar:** al unir a `cloudflare` (después, a `dev`), en `torneos-api-dev`. Producción se publica al empujar una etiqueta `cf-N`, en un ambiente de GitHub que pide
la aprobación de Pacha; después de la etapa 6, al unir a `main`, como hoy. No sirve un botón manual: GitHub solo lo muestra si el archivo está en `main` **[L]**.
Publicar reinicia el objeto **[L]**: se cortan los pedidos en vuelo y los flujos. **Nunca durante un torneo.** El Worker reintenta una vez las lecturas; una escritura cortada responde 503, y reenviar un round es seguro porque lleva su
número.

**Volver a una versión anterior** es `wrangler rollback` **[L]**
([rollback](https://developers.cloudflare.com/workers/versions-and-deployments/rollbacks/)). No deshace datos ni esquema: por eso las migraciones solo agregan.

## Secretos

| Secreto | Dónde | Quién lo pone |
|---|---|---|
| `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `BREVO_API_KEY` | Worker, por ambiente. En producción, **los mismos valores que el Render que se reemplaza** | Pacha |
| `FIREBASE_PROJECT_ID`, `MAIL_FROM`, `ORGANIZER_EMAIL`, `CORS_ORIGINS`, `APP_ENV`, `BASE` | configuración del Worker | el repo |
| `LLAVE_DE_MUDANZA` | Worker de producción y PC de Pacha, desde la etapa 3 hasta el fin de la 5. Otra, inventada, en `torneos-api-dev` desde la etapa 1 | Pacha |
| Permiso para publicar Workers; desde la etapa 3, también para el depósito de copias en R2, que Pacha activa en el panel | GitHub Actions | Pacha |
| Conexión a Neon, para `cerrar`, `ida` y `vuelta` | la PC de Pacha, en su `.env`; no va a GitHub | Pacha |
| Clave pública de las copias | el repo | Pacha genera el par y guarda la privada |

**`BREVO_API_KEY` no se pone ni en `torneos-api-dev` ni en los ensayos.** Los ensayos usan copias reales: con la clave, un plazo vencido o un correo pendiente le llegaría a las familias, y otra vez desde Render. Sin ella los
correos quedan retenidos, como hoy. Se pone la noche del cambio, antes de abrir. `R10` prueba el envío en `torneos-api-dev`, con datos inventados y una clave que Pacha pone y quita.

**Llaves de prueba, solo con `APP_ENV=test`:** el reloj falso (`X-Test-Now`), la semilla del sorteo (`X-Test-Seed`), qué objeto usar (`X-Test-Base`) y una clave pública de Firebase inventada (`FIREBASE_TEST_JWK`).
Con ellas van la ruta que deja a la suite leer y escribir la base, una que hace sonar la alarma, la dirección de un Brevo fingido (`BREVO_URL`) y la de Python para lo no portado (`PYTHON_URL`). En cualquier otro ambiente el Worker responde 500 a todo si alguna está puesta, y el CI no lo publica.

## Observabilidad

- Registro propio en una línea por pedido: operación, código, milisegundos, filas leídas y un identificador. **Nunca** cuerpo, nombre, CI ni correo.
- **Apagar los registros automáticos** (`invocation_logs: false`): guardan la dirección completa **[L]**
  ([registros](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)), y `GET /athletes?q=` lleva nombres y CI de menores.
- Un aviso por correo si hay `5xx` y otro por gasto. **Sin tope de gasto:** al llegar a él, Cloudflare apaga los Workers de toda la cuenta **[L]**
  ([gasto](https://developers.cloudflare.com/billing/manage/spend-management/)), y sería justo un día de torneo.

## Copias

| Contra qué | Con qué |
|---|---|
| Un error de alguien o del código | la ruta `restaurar`, que vuelve el objeto a cualquier punto de los últimos 30 días **[L]**. Se pierde lo escrito después, de todos los torneos: es un solo objeto. Vuelve también la bandeja: un correo ya enviado puede quedar otra vez pendiente. Por eso, tras restaurar, queda cerrado, se revisa la bandeja y recién después se abre. En local no se puede probar **[L]**: se ensaya en la etapa 3 |
| Perder el objeto | todas las noches el Worker vuelca la base, la cifra con la clave pública y la deja en R2, treinta días |
| Perder la cuenta de Cloudflare | antes y después de cada torneo, Pacha baja una copia a su PC con `cf durable-objects export` (y `--jurisdiction us` si el objeto quedó así), que salió el 22 de diciembre **[L]** ([exportar](https://developers.cloudflare.com/durable-objects/observability/export-database/)) |

Ese comando da el archivo `.sqlite` entero, sin cifrar y con datos de menores, y **puede no traer lo último que se escribió [L]**: sirve de copia, no para volver atrás. Para eso está `vuelta`, que lee el objeto en el momento.
La copia de la noche se restaura una vez antes del cambio y después una vez por mes, levantando `entry/node.ts` con ella en una PC: no hace falta la llave de mudanza. Para reponer un objeto perdido sí: se vuelve a poner.

## Costos

| Al mes | Hoy | Durante | Después |
|---|---|---|---|
| Servidor | Render gratis, que se duerme; 7 USD con torneo | lo de hoy, más 5 de Workers | 5 |
| Base, copias y correos | 0 | 0 | 0 |
| **Total** | **0 a 7** | **5 a 12** | **5** |

**El mes de un torneo.** Cada página de hoy son 61 pedidos y se refresca cada 5 segundos. Diez horas, con 2 ms de cálculo por pedido **[S]** y sin contar la caché de Vercel:

| Personas a la vez | Pedidos | Workers | Objeto | Cálculo | Con los 5 |
|---|---|---|---|---|---|
| 25 (500, media hora cada una) | 11 millones | 0,3 | 1,5 | 0 | **7** |
| 50 | 22 millones | 3,6 | 3,2 | 0,3 | **12** |
| 500 | 220 millones | 62,9 | 32,8 | 8,2 | **109** |

Un objeto despierto todo el mes gasta 332.000 GB-s de los 400.000 incluidos; la base pesa menos de un MB de los 5 GB incluidos. Las filas leídas tienen un cupo de
25.000 millones y después cuestan 0,001 USD el millón: solo podrían sumar en el peor caso.
Precios del 23 de diciembre **[L]**: [Workers](https://developers.cloudflare.com/workers/platform/pricing/), [Durable Objects](https://developers.cloudflare.com/durable-objects/platform/pricing/).

**Por qué no gratis:** el plan gratis corta a los 10 ms de cálculo por pedido, y una contraseña del equipo gasta unos 300. También corta todo a los 100.000 pedidos del día.

## Salida a Amazon

Es más difícil que con Neon, y conviene saberlo: la base deja de ser Postgres.

| Pieza | En Cloudflare | En Amazon |
|---|---|---|
| Servidor | `entry/worker.ts` y `entry/object.ts` | `entry/node.ts` en **una** máquina con disco |
| Base | SQLite en el objeto | el mismo archivo SQLite, en ese disco |
| Alarma | la del objeto | un temporizador del proceso |
| Copias | R2 y los 30 días | copias del disco y del archivo a S3 |

- **[M]** Las mismas reglas y consultas corrieron en los dos lados con el mismo resultado. El CI corre la suite sobre `entry/node.ts` en cada PR, así que la salida no se pudre.
- **Es una sola máquina.** Si algún día hacen falta varias, hay que volver a Postgres: los datos salen, porque SQLite se lee con cualquier herramienta, pero `store/` se escribe de nuevo.
- Con dirección propia, el cambio es de DNS y Kike no toca nada.
