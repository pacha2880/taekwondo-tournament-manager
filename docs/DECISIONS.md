# Decisiones vigentes

El porqué de lo que el código no puede explicar solo. Una línea por decisión, por área y en presente. Si una decisión
cambia, se reescribe su línea; la anterior queda en git (la versión con fechas y contexto: `git show 784ffca:docs/DECISIONS.md`).

## Infraestructura

- **Render + Neon.** Gratis sin vencimiento: el Postgres gratis de Render expira a los 90 días. Los dos en Ohio, para
  no cruzar el país en cada consulta.
- **Imagen Docker**, no el runtime de Python de Render: corre lo mismo que se probó.
- **Las migraciones corren al arrancar el contenedor.** Vale porque hay una sola instancia; con varias habría que
  moverlas a un paso de release.
- **Conexión directa de Neon, sin `-pooler`:** pgbouncer rompe las migraciones y los prepared statements de psycopg 3.
- **`APP_ENV` explícito.** No se puede deducir «producción» de `DATABASE_URL`. `production` y `staging` no arrancan con
  credenciales por defecto ni con `SECRET_KEY` de menos de 32 bytes; solo `staging` admite `CORS_ORIGINS=*`, para que
  el frontend pruebe desde cualquier origen.
- **Un solo proceso de uvicorn.** El contador de versión de `/live`, su caché y el vigilante de correos viven en
  memoria. Con varios, la versión tendría que salir de la base (`LISTEN/NOTIFY`).
- **A lo sumo 12 pedidos con sesión a la vez** (`get_db`); el resto espera su turno sin ocupar un hilo ni una conexión. Un
  pedido retiene su conexión mientras espera otro hilo para armar la respuesta: sin ese tope, los 58 pedidos juntos de la
  página de un torneo en curso tomaban las 15 conexiones y los 40 hilos, y nadie avanzaba hasta el `500` de los 30 s. Tiene
  que ser menor que el pool: las que sobran son para la verificación del token, `/live` y el vigilante de correos.
- **El día del evento hacen falta 0,5 CPU o más** (plan pago) y que el servicio no se duerma: con 300 pantallas en
  vivo el p95 es 0,4 s sin límite de CPU, 0,7 s con 0,3 y 3 s con 0,1.
- **La versión vive en `app/version.py`**, no en `git describe`: la imagen no tiene historial. `/health` la muestra para
  comprobar un deploy.

## Contrato y errores

- **Solo API.** El panel HTML se quitó porque el frontend externo lo cubre (código en el tag `v0.6.0`).
- **`dev` es un entorno compartido con el frontend.** Un cambio incompatible se acuerda antes de llegar ahí: volver
  obligatorio un filtro ya obligó a un rollback. El camino es expandir, migrar y recién después contraer.
- **`operationId` = nombre de la función, y los tags son fijos:** los generadores de clientes nombran con eso sus
  métodos y clases.
- **`detail` está en español y listo para mostrar.** `app/errors.py` traduce solo el `msg` de los 422 de formato y los 404
  y 405 del enrutador; `loc`, `type`, `ctx` y los códigos no cambian, porque el frontend decide por ellos.
- **El 422 de negocio se explica en la descripción del endpoint**, no en `errors()`: pisaría la respuesta estándar de
  FastAPI.
- **«Faltan los dos atletas» da 400 al cargar un round y 409 al llamar o registrar un retiro.** Es una inconsistencia ya
  publicada que no se corrige para no cambiar códigos.
- **Un reintento no falla ni cambia nada:** la mesa carga desde el celular con mala señal. Repetir el mismo puntaje de
  poomsae da 200, quitar una marca que no está da 204, y `round_number` tiene que ser el siguiente para que un round
  reenviado se rechace en vez de contarse dos veces.
- **Los nombres viajan con los ids** (`fill_athlete_details`): todo consumidor los necesita.
- **Los pesos son `float` con un decimal como máximo:** `Decimal` viajaría como texto. Con más decimales da 422, porque
  48,05 kg caería entre dos divisiones. Se valida solo al entrar: los `*Read` devuelven lo que ya esté guardado.
- **El peso de una persona es mayor que 0 y llega a 300 kg,** el declarado y el de la balanza: atrapa un cero o un dígito de más
  al escribir. Los límites de las categorías no tienen ese tope.
- **Los listados no se paginan y sus filtros son opcionales**, porque el frontend depende del listado completo.

## Acceso, roles y cuentas

- **Token en la cabecera, no cookie:** sin CSRF y sin cookies de terceros. JWT HS256 de 8 horas, sin renovación: cubre una
  jornada. El botón de pánico es cambiar `SECRET_KEY`.
- **30 s de margen al verificar un token** (`leeway`): los relojes se corrigen hacia atrás.
- **Con token se ven más filas, nunca otra forma de respuesta.** Un torneo en `draft` sin token es 404; los inscritos
  antes del Pesaje, 403.
- **Los roles y `is_active` se leen de la base en cada request**, así un cambio vale desde el siguiente. El admin del
  `.env` es superadmin y no tiene fila en `team_users`.
- **Los usuarios del equipo son del sistema, no de un torneo ni de un área:** son pocas personas y el frontend filtra.
- **Cuentas con Firebase y PyJWT**, sin `firebase-admin`: para verificar basta el id del proyecto y las claves públicas de
  Google. `RS256` fijo; un `kid` desconocido dispara como mucho una bajada por minuto, las claves vencen a la hora y si
  no se pueden bajar es 503, nunca un token aceptado sin verificar.
- **Los dos tipos de token no se mezclan:** el de una cuenta solo sirve en `/account`, y el del equipo ahí no entra.
- **El correo tiene que estar verificado (403)** antes de crear la cuenta: ahí llegan las listas de menores.
- **Un atleta ajeno es 404**, para no revelar que existe. Con un CI repetido, la cuenta pide al organizador que lo
  vincule: reclamarlo con solo el CI dejaría apropiarse de un menor. El 409 por CI y `similar_athlete_ids` dejan
  averiguar si alguien existe; se acepta, con un tope de 200 atletas por cuenta.
- **El doble de Firebase entra solo por `dependency_overrides`:** en producción no hay forma de activarlo.

## Ciclo del torneo y pesaje

- **Un solo camino, con una acción por paso y sin vuelta atrás:** `draft` → `registration_open` → `weigh_in` →
  `in_progress` → `finished`. Un `PATCH` de estado escondería condiciones y permitiría saltos.
- **`weigh_in` se calcula al leer** (fecha límite vencida), sin cron: `tournament.status` ya lo aplica y se escribe en
  `stored_status`.
- **La fecha límite cae antes del día del torneo contado en UTC:** así no hace falta guardar la zona (en Bolivia, las
  19:59 de la víspera). Vencida no se mueve, porque la lista ya es pública.
- **Con inscritos, el torneo no cambia de año (409):** la edad es año del torneo menos año de nacimiento (WT, Art. 4).
- **El peso oficial vive en la inscripción**; `weight_kg` del atleta es el declarado. Sin tolerancia. El admin elige
  segundo pesaje o descalificación.
- **En público, un primer pesaje fallido se ve como `pending`** hasta que haya resultado, y los kilos nunca: hay menores.
- **`start` cierra el pesaje:** `pending` pasa a `no_show`, y `failed_first` y `second_allowed` a `disqualified`.
- **`finish` hace definitivos los resultados:** exige todo jugado, cierra las correcciones y libera la edición de atletas.

## Categorías e inscripción

- **Las categorías salen de la estructura del torneo** (grupo de grado × género × edad × peso) y no se crean a mano. Los
  grupos y las edades se guardan como cortes, así no puede haber huecos ni solapes. Se edita entera, solo en `draft`; lo
  que sigue correspondiendo conserva su `id`.
- **La Copa Diamante es solo el valor inicial**, de la convocatoria real del club. Los tests repiten sus límites a mano
  para detectar un error de tipeo en la constante.
- **Festival es fijo:** hasta 9 años, una lista por género, sin llave, pesaje ni podio; todos reciben oro.
- **Una inscripción por modalidad y torneo**, garantizada por `register_athlete` y el bloqueo del torneo: una
  restricción en la base obligaría a copiar torneo y modalidad en la inscripción.
- **Editar a un atleta que deja de encajar pide confirmar** y entonces mueve su inscripción a la categoría de la misma
  modalidad donde ahora encaja, con el pesaje reiniciado; solo si no hay ninguna, lo retira. En curso, 409; finalizado,
  no se toca.
- **El CI se escribe o se declara que no tiene** (`has_no_ci`), porque hay niños sin CI y sin él solo queda avisar de un posible
  repetido. No se guarda la declaración: `ci` nulo ya lo dice. **Es único**, en el formato boliviano de `CI_REGEX`. Se valida con una función y no
  con `Field(pattern=)`, que respondería en inglés; el patrón se publica igual en el OpenAPI.
- **La búsqueda filtra en Python** para ignorar tildes: SQLite no tiene `unaccent`. Alcanza con miles de atletas.
- **El club es una entidad**, para no repetir nombres mal escritos.
- **Cada inscripción guarda el club con el que compite** (`competing_club.py`), y todo lo del torneo usa ese. Si el atleta cambia
  de club, lo siguen sus inscripciones de torneos con inscripciones abiertas; en pesaje o en curso, solo si lo cambia un admin;
  finalizado, nunca. Nadie recibe un error. En un torneo se compite por un solo club: la segunda inscripción toma el de la primera.
- **Dos clubes no pueden diferir solo en mayúsculas, tildes o espacios** (`normalized_name`, la misma comparación que los atletas
  parecidos): partirían los puntos del ranking. Se compara en Python, así que dos nombres parecidos creados a la vez podrían
  pasar los dos; la base solo frena el nombre idéntico. Los guardados antes no se tocan.

## Llaves y resultados

- **`start` sortea todas las llaves con 2 o más inscritos** y no se re-sortean. Los descalificados entran y pierden sin
  pelear, así se ve qué pasó.
- **Prioridades del sorteo:** pases directos a habilitados, primero de los clubes con más gente; cada descalificado con un
  habilitado; después, el mínimo de choques entre compañeros de club; el resto, al azar. `seeding_order` evita que dos
  pases directos se crucen.
- **`walkover`, `no_contest` y `bye` son estados propios:** el frontend no deduce nada de un ganador nulo. `walkover` por
  retiro lleva `forfeited_athlete_id`; sin él, es automático.
- **Un abandono con rounds cargados es `finished`, no `walkover`:** perdió peleando y puede llevar medalla.
- **`in_combat` es un campo aparte** (pendiente con rounds), no un `status` nuevo: `status` ya es contrato.
- **Corregir reemplaza el resultado entero**, solo el admin, con bitácora y hasta `correction_window_minutes` desde el
  resultado original (si no, cada corrección alargaría el plazo). Se bloquea si el combate siguiente tiene rounds o ya no
  está pendiente.
- **Un round no termina empatado (422):** la mesa carga la diferencia.
- **La exhibición es una llave sin categoría** (`category_id` nulo, 2 rounds) y no suma: su campeón ya tiene su oro.

## Medallas, ranking y premiación

- **Un solo bronce**, en combate y en poomsae. En combate es de quien perdió peleando con el campeón su semifinal o, si no
  hubo, la otra; quien se retiró en semifinal lo lleva solo si nadie perdió peleando.
- **Retirarse en la final conserva la plata:** llegó peleando. Un descalificado en el pesaje nunca lleva medalla.
- **«Sin pelea» es ganar solo por pases directos o walkovers automáticos.** Define quién es candidato a exhibición. En el
  ranking, el campeón de una llave suma siempre `points_gold`; solo el único inscrito suma `points_without_fight`.
- **Los puntos son del torneo y se fijan en `draft`,** para que el ranking no cambie de reglas en marcha.
- **Podio y ranking se calculan al pedirlos** y crecen con el torneo. `category_medals` es la única fuente: podio, ranking y
  premiación parten de ahí.
- **La entrega de un premio se puede marcar con un lugar provisional y no se revierte** si el lugar cambia: lo decide la
  persona, que ve el lugar nuevo.
- **El acta son datos:** la imprime el frontend. La de poomsae da 422 hasta que haya un formato propio.

## Poomsae

- **Tablas propias** (`PoomsaeScore`, `PoomsaeScoreCorrection`): `Match` y `RoundScore` son de combate. La bitácora cuelga de la
  inscripción porque corregir a `null` borra el puntaje.
- **Un puntaje final, sin empates (422):** los pulsadores del club ya promedian jueces, formas y desempate. El del
  desempate reemplaza al original.
- **Los mínimos de medalla son del grupo de grado y valen solo para el único inscrito.** Nulo es sin mínimo. Si no llega a
  ninguno, tampoco tiene lugar en la premiación, para que nadie le entregue un oro; en la clasificación sigue primero.
- **`finish` exige puntaje o marca de ausente** de cada competidor: sin la marca, el primer ausente dejaba el torneo sin
  poder terminar. El ausente cuenta como inscrito, sin lugar ni medalla.
- **No se pesa ni entra a la cola de combates**, y un descalificado por peso en combate sigue en poomsae.

## Día del evento

- **El área es de la categoría,** que pelea entera en ella; las que no tienen se reparten al iniciar por cantidad de
  combates. La cola va por ronda de la llave, para que nadie pelee dos veces seguidas.
- **Un retiro deshecho nunca queda fuera de las colas:** si su área se borró, entra justo antes de su combate siguiente, para
  que se pelee antes que él.
- **La inspección es una sola mesa** para todas las áreas. `phase` va aparte de `status`; `ready` se cumple solo con los
  dos lados inspeccionados.
- **No hay botón «iniciar» ni marcador en vivo:** la mesa carga cada round al terminarlo. Por eso la hora estimada se
  calcula al leer, con la hora real de fin del último combate del área, y no se guarda.
- **SSE escrito a mano, una foto por versión y un solo sondeo compartido:** con 300 clientes gasta 4 veces menos CPU que
  el envoltorio de FastAPI. `/live` abre sesiones cortas propias porque `get_db` retendría la conexión todo el stream.

## Correos de cierre

- **Todo correo pasa por la bandeja, en la misma transacción que lo genera,** y se envía después: si Brevo falla no se
  pierde. Sale una vez por torneo, garantizado por `closing_emails_queued_at` y el bloqueo de la fila.
- **Un vigilante dentro del proceso**, al arrancar y cada minuto, en vez de cron: el servicio dormido arranca con el
  primer request.
- **Brevo caído (sin red, 429, 5xx) corta la vuelta en el primer correo,** que suma su intento como sonda. Antes una caída
  de 5 minutos dejaba toda la bandeja en `failed`. Un 401 o 403 deja el correo `held` sin gastar intentos.
- **Los `held` no salen solos** al configurar la clave: podrían ser listas viejas de `dev`. El admin los reintenta.
- **Los correos no llevan CI, fecha de nacimiento ni peso**, y la clave de Brevo se tapa en los errores guardados.

## Alertas

- **Alerta todo `logger.error` de la app y todo `500`,** con un solo manejador de `logging`: un error nuevo avisa sin tocar
  nada más. Lo que no pide una acción se registra como `warning`.
- **Una alerta lleva el tipo de error y el archivo y la línea, o la ruta, nunca el texto de la excepción ni los datos del
  mensaje:** ahí viajan nombres y CI de menores, y la alerta sale a un servicio de terceros. El detalle está en el log de Render.
- **Se manda a una dirección HTTP configurable** (`ALERTS_URL`), no a Telegram: el canal, las repetidas y los reintentos son
  del servicio de alertas ([pacha-hub](https://github.com/pacha2880/pacha-hub/blob/main/docs/ALERTAS.md)), que comparten
  varios proyectos.
- **Sale en un hilo aparte con una cola de 50;** lo que no entra se descarta. Un servicio de alertas caído no frena a una mesa,
  y al apagar se lo espera 3 segundos como mucho.
- **`logging.basicConfig()` en `main.py` no es decorativo:** sin un manejador en la raíz, el de las alertas apaga el que Python
  usa por defecto y los errores de la app dejan de verse en el log.

## Concurrencia

- **Quien revisa un estado antes de escribir bloquea primero el torneo y después la fila, y la relee.** Sin eso, dos
  requests a la vez pasan los dos la revisión. Con varios torneos, por `id` ascendente, y el atleta al final. SQLite
  ignora los bloqueos: estas carreras solo se prueban en Postgres.
- **La unicidad la decide la base:** el choque de dos altas simultáneas se traduce al mismo 409 que el caso normal.
- **El pesaje también bloquea el torneo:** sin eso, `start` pisaba un pesaje recién confirmado con `no_show`.

## Código y pruebas

- **Sin comentarios ni docstrings** (pedido de Pacha: la IA lee código, no comentarios). Las descripciones de enums y
  modelos van en `__doc__ = "..."` porque Pydantic las publica en `/docs`.
- **Las migraciones solo agregan dentro de `0.x`**, para poder volver a un tag anterior sobre una base ya migrada. Por eso
  `Bracket.tournament_id` es nula en la base aunque el código siempre la llena.
- **El oráculo del simulador y las reglas del caos no importan `app`:** una regla rota se confirmaría a sí misma. El sorteo
  se siembra parcheando `generate_bracket` desde el test, para no tener código de pruebas en producción.
- **El inventario de rutas sale de `app.openapi()`:** FastAPI anida los routers incluidos y `app.routes` no los lista.
- **`FrozenClock` en todos los tests:** el reloj de WSL retrocede y un torneo recién cerrado volvía a parecer abierto.
- **psycopg 3**, con su soporte oficial en SQLAlchemy 2. `ALTER TYPE ... ADD VALUE` va en `autocommit_block`, y un downgrade
  no quita valores de un enum: Postgres no lo permite.

## Descartado

- Inscripción por planilla: cada uno se inscribe con su cuenta. Integración con el WordPress del club.
- Categorías por estatura, grados editables, plantillas de categorías con nombre y fusión de pesos contiguos.
- Editar un round suelto (se corrige el combate entero) y duración de combate por categoría.
- `tiebreak_score` en poomsae y dos bronces configurables, hasta que Abel los pida.
- LLM en la app: ninguna necesidad del dominio lo pide.
