# Refinamiento del backlog (2026-12-01): notas y razonamiento

Archivo de trabajo, no se commitea. Va juntando lo que dicen los subagentes y lo que concluyo yo.

## 1. Punto de partida

- **En producción:** la 0.10.0 (podios, ranking, exhibición y retiro). El ciclo del torneo funciona completo con
  kyorugi: preparación, inscripción, pesaje, llaves, combates, resultados.
- **BACKLOG actual:**
  - 0.11.0: cuentas con Firebase e inscripción pública (con foto de perfil en R2).
  - 0.12.0: Poomsae y las dos modalidades.
  - «Más adelante»: el día del evento (mesa de inspección, numeración, áreas, horario, replanificar), roles de
    pesaje e inspector, vista pública de los combates siguientes, editar un round, acta imprimible, etc.
- **Pedido del usuario hoy, sin un spec que lo detalle:**
  - Pantalla pública con la **cola de combates**, cada uno con su **área de competición** asignada.
  - **Orden de los combates editable** y una **hora estimada** por combate (unos 10 minutos cada uno).
  - **Fases de un combate:** pendiente → llamado al área de inspección → atletas habilitados después de
    inspeccionarlos → listos para combatir → en combate (se cargan los rounds) → finalizado.
  - Es lo mismo que «El día del evento» de «Más adelante», pero con más detalle. Hoy no está en ninguna versión.
- **Tres sesiones de diseño** con trabajo sin commitear (hay que evaluar sus conclusiones):
  - [Diseño: modo caos](#local_b90b9c23-b8f5-435e-9804-7509e70cc774), en `adoring-kilby-90b29a`.
  - [Diseño: pantalla pública de marcador en vivo](#local_bbb9ace9-a216-46a8-8271-f2dba9c8bbba), en
    `elated-borg-4d2ccd`: ya tiene una migración de áreas y marcador en vivo.
  - [Diseño: simulador de torneos](#local_8ecd8d2e-bd33-4cf7-88bd-2e40ac1badb1), en `heuristic-archimedes-bebc06`.

## 2. Observaciones de los subagentes

### PM A (sonnet, mirada del día del evento)

Tesis: lo que falta es poder dirigir un gimnasio con 3 áreas y 300 atletas. Firebase no bloquea nada, porque el admin
ya carga las inscripciones.

| Versión | Contenido |
|---|---|
| 0.11.0 | Áreas por torneo; al iniciar, cada combate recibe número, área y hora estimada (~10 min, configurable); fases del combate; reordenar la cola (recalcula horas). Incompatible: `status` del combate con 6 valores. Va primero para romper el contrato una sola vez. |
| 0.12.0 | Pantalla pública: cola por área, combates pendientes por categoría, caché de pocos segundos con ETag (500 espectadores son ~100 req/s; medir antes). Reglamento público y link al club. Todo aditivo. |
| 0.13.0 | Roles (pesaje, inspector) sobre el login actual, que Firebase absorbe después; editar un round con auditoría; acta imprimible; aviso de atleta duplicado. |
| 0.14.0 | Cuentas con Firebase e inscripción pública: un solo corte de autenticación. |
| 0.15.0 | Poomsae: reusa áreas y cola. |

Saca: la foto de perfil (R2), las fotos del torneo y el PDF adjunto.

Lo primero que preguntaría: ¿cuándo es la próxima Copa?

### Repos de GitHub de torneos y brackets en general (8 repos)

Los más cercanos a nosotros:
- **evroon/bracket:** FastAPI + Postgres, el más parecido. Tiene canchas, `position_in_schedule`, duración (15 min) y
  margen (5 min) por torneo, con override por partido.
- **CourtHive/tmx** y **tods-competition-factory:** los más completos en operación de canchas.
  - Estados `called`, `live` y `suspended`.
  - Agenda derivada de `timeItems`, que guarda el historial.
  - Modo plan, conflictos, impresión de hojas y tarjetas de cancha.

Con ideas puntuales:
- **brackets-manager.js:** estados `locked`, `waiting`, `ready`, `running`, `completed`, y evento `entity.changed`.
- **Tournamenter:** pantalla tipo slides para TV.
- **badminton_tournament_planner:** programa en borrador que se revisa y bloquea; pantalla de sala; horario por
  jugador.
- **Challonge-Scheduler:** cola global; la próxima cancha libre toma el siguiente partido.

Lo aprovechable:
- **P0:**
  - El área es una entidad del torneo.
  - Cola por área con posición explícita. Reordenar es atómico: se manda la lista completa de ids.
  - Estados del combate validados en el servidor.
  - La hora estimada se **calcula, no se guarda**: inicio del área + Σ(duración + margen) de los combates anteriores.
    Se recalcula con los tiempos reales.
- **P1:**
  - Pantalla pública «ahora y próximos N» por área.
  - Aviso de conflictos: mismo atleta, descanso mínimo.
  - Borrador del programa y después bloquearlo.
  - Historial de eventos del combate (`MatchEvent`, append-only) como auditoría.
- **P2:**
  - Reprogramar, con «lesionado» y «no se presentó».
  - Rol de operador de un área.
  - Exportar e imprimir (programa por área, hoja de combate, horario por club).
  - Notificaciones.
- **P3:** doble eliminación y repechaje, offline, embargo de publicación.

### Crítico haiku 1 (huecos y sobrantes)

- **Fallas del backlog:**
  - El bloque «El día del evento» repite ítems y mezcla estados de atleta («habilitado») con estados del combate.
  - «Editar un round» contradice DECISIONS 2026-10-26.
  - Los roles de inspector dependen de las cuentas, pero el backlog no lo dice.
  - El link al club es cosa del frontend, no de la API.
- **Lo que falta:**
  - Protestas y reclamos.
  - Empate en un round: hoy da 422 y no hay punto de oro ni desempate.
  - Lesión o retiro entre rounds: hoy el retiro solo se permite sin rounds.
  - Corregir un combate ya finalizado, con la cascada.
  - Bitácora de cambios.
  - Check-in de llegada al pabellón.
  - **Servidor que no se duerma el día del evento** (Render free tarda 30-50 s en despertar).
  - Exportar todo para un corte de internet.
  - Dos mesas cargando a la vez (hoy, un 500).
  - Guardar cuándo empieza y termina cada combate, para corregir la hora estimada.
  - Personal asignado a cada área.
  - Vista del área para quien llama a los atletas.
- **Lo que sobra:**
  - Fotos del torneo y PDF adjunto: son documentos de menores.
  - Acta en `.docx` desde la API: que imprima el frontend con datos de la API.
  - Editar un round: ya se decidió que no.
  - Pendientes por categoría: sale de la cola.
  - Optimizar `start`.
  - Ranking anual y notificaciones push.
- **Dependencias ocultas:**
  - El orden editable frente a «las llaves no se re-sortean».
  - Las áreas se cierran antes de `start`.
  - La inspección de un combate frente al `cleared` del pesaje: hay que nombrarlos distinto.
  - Duplicados sin CI: se resuelve en 0.11, porque la inscripción pública los multiplica.

### PM B (sonnet, mirada de plataforma), antes del debate

| Versión | Contenido |
|---|---|
| 0.11.0 | **El combate se puede operar.** `Match.stage` **aparte** de `status` (scheduled → called → inspected → ready → fighting; «en combate» sale del primer round), así que **no rompe nada**. Área por torneo, orden, hora estimada calculada al leer, numeración, reorden con bloqueo optimista y cola pública. Las fases y la planificación son un «turno» que poomsae puede reusar. |
| 0.12.0 | Roles (mesa, inspector, pesaje) sobre el login actual, con una tabla `users(role)` independiente del token. Caché con ETag y Render pago antes del evento. |
| 0.13.0 | Firebase, inscripción pública y duplicados. |
| 0.14.0 | Poomsae y acta imprimible. |

Los dos PM coinciden en lo central: **el día del evento va antes que Firebase**, y los roles se pueden hacer sin
Firebase.

Diferencias:
- `status` con 6 valores (incompatible) contra `stage` aparte (compatible).
- Dónde van la edición de un round y el acta.

### Repos de artes marciales y taekwondo (9 repos más MartialMatch)

- **Revisados:**
  - KendoTournamentManager: RBAC, acceso de invitado por QR, PDF de planillas y diplomas.
  - tku-sparring/Kyorbit, de taekwondo: un dispositivo reclama el combate durante 30 minutos, y cada cambio de estado
    queda auditado.
  - Los otros: JudoShiai (categorías por tatami, pesaje con escáner), Ipponboard, axelboc/taekwon, cleobis/karate y TMX.
- **MartialMatch** (comercial) es la mejor referencia de producto:
  - categorías arrastradas a cada mat;
  - mover combates en bloque y bloquear los que están en vivo;
  - hora estimada pública con el atraso de cada mat;
  - locutor que llama a los competidores;
  - roles de staff (árbitro, mesa de verificación, resultados).
- **Ranking de specs, por cuántos repos las tienen:**
  - áreas como entidad (6);
  - pantalla pública por área (5);
  - roles de mesa y locutor (4);
  - impresión (4);
  - cola editable (3);
  - estados y llamado con auditoría (3);
  - exportar a CSV (3);
  - hora estimada (2);
  - repechaje (1);
  - equipos (3, fuera de alcance);
  - offline (3, no encaja con una API).
- **Advertencias:**
  - Ningún repo abierto cubre el ciclo completo que ya tenemos.
  - El registro público de Kendo tuvo issues de seguridad: es un riesgo a cuidar cuando abramos la inscripción
    pública.

### Debate entre los PM (ronda 2)

**En qué coinciden:**
- `stage` va aparte de `status`; nadie rompe el contrato.
- La hora estimada se calcula al leer.
- Reordenar usa bloqueo optimista, que arregla también el 500 entre mesas.
- Los tiempos reales de inicio y fin se guardan desde el principio.
- El día del evento va antes que Firebase, y Firebase antes que Poomsae.
- Render pago, o un ping, el día del evento.
- Fuera de las versiones: R2, fotos, PDF adjunto y editar un round suelto.

**PM A cede:**
- Acepta un `Slot`, un turno reusable por poomsae al que apunta `Match`.
- Sube el acta al bloque del evento.

**PM B cede:**
- Pide preguntarle primero a Abel la fecha de la Copa.
- Mueve los roles a la 0.11.0.
- Pone el check-in como una fase de `stage`.

**Sin acuerdo:**
- Dónde va el caché: B lo quiere ya en la 0.11.0; A, en la 0.12.0.
- Dónde van la corrección de resultados, la bitácora y las protestas: A las pone en la 0.12.0 con los roles; B, en la 0.13.0 juntas.
- Cuánto entra en la 0.11.0: B la carga mucho.

**Orden final de A:**

| Versión | Contenido |
|---|---|
| 0.11.0 | Slot, áreas, cola pública, stage, bloqueo optimista, tiempos reales |
| 0.12.0 | Roles, caché, check-in, empate, lesión, corrección con bitácora, acta |
| 0.13.0 | Firebase |
| 0.14.0 | Poomsae |

**Orden final de B:**

| Versión | Contenido |
|---|---|
| Antes | Preguntas a Abel |
| 0.11.0 | stage, áreas, orden, hora, roles, concurrencia, tiempos, check-in, caché |
| 0.12.0 | Cola pública, pendientes por categoría, empate, lesión |
| 0.13.0 | Corrección, auditoría, protestas, acta |
| 0.14.0 | Firebase |
| 0.15.0 | Poomsae |

### Crítico haiku 2 (completitud del ciclo, por actor)

- No hay ningún endpoint que liste los combates de un torneo o de un atleta. Para la vista general, Kike tiene que
  recorrer cientos de categorías.
- **Faltan:**
  - `GET /tournaments/{id}/live` (áreas, cola, combate en curso, próximos): un solo payload para la pantalla
    pública y la mesa.
  - `GET /athletes/{id}/fights` y `GET /clubs/{id}/fights`, para que el entrenador o el padre sepa cuándo y dónde
    pelea cada atleta.
  - **Inspección por atleta, no por combate** (`inspected_at` en la inscripción): el mismo atleta no se inspecciona
    en cada pelea.
  - Duplicar un torneo para el siguiente.
- **Pesaje:** guardar cuándo y quién pesó. Poder cerrar el pesaje por categoría, y que quien llegó tarde pueda volver
  a entrar.
- **Token:** dura 8 horas sin renovación; puede vencer a mitad del día del evento.
- **Penalizaciones y desempate:** faltan, y un empate hoy no se puede cerrar.

### Investigación web (reglas WT 2026 y productos)

- **WT, Art. 10, sala de llamado:**
  - Se llama al atleta 3 veces desde 30 minutos antes. Si no aparece, queda descalificado.
  - Después vienen la inspección (cuerpo, uniforme, equipo) y el paso al área.
  - Coincide con las fases del usuario: llamado → inspección → en área.
- **WT, Art. 16, expl. 4:** hay dos tipos de ausencia.
  - Quien no pasó el pesaje: el resultado se resuelve en la llave, sin árbitro. Es nuestro walkover automático.
  - Quien pasó el pesaje pero no se presentó al llamado: el árbitro declara ganador al rival. Es nuestro **retiro**.
  - Coincide con lo que acabamos de implementar.
- **Motivo de la victoria:** RSC, PTF, PTG, GDP, SUP, WDR, DSQ, PUN, DQB. Hoy no lo guardamos; sirve para las actas.
- **Formato del combate (Art. 7):**
  - 3 rounds de 2 minutos con 1 de descanso, más un round de oro de 1 minuto.
  - En «mejor de 3», un round empatado se resuelve por **superioridad**.
  - El delegado técnico puede acortar los rounds: la duración debe ser **configurable por categoría**.
- **Horarios:**
  - 8 minutos de reglamento más 1 o 2 de entrada y salida dan **10 a 12 minutos por combate**: los 10 del usuario
    son razonables.
  - Los byes y las descalificaciones del pesaje duran 0. Un retiro, unos 2 minutos.
  - Hay que recalcular con los tiempos reales.
- **Correcciones:** la WT permite corregir hasta 30 minutos después; un DQB obliga a recalcular. Todo eso pide
  bitácora y corrección.
- **Smoothcomp:**
  - cola por área con el bull pen;
  - hora estimada de fin de cada llave;
  - buscador «Find matches» para familias, con la hora de su atleta;
  - pantallas de podio y de mejor academia.
- **JudoManager:** orden por área y por bloques; toda la ronda 1 antes de la ronda 2; árbitros asignados a cada
  área; pesaje con QR.
- **Tiempo real:** polling cada 5 a 10 segundos con ETag/304 alcanza para la escala de este torneo. SSE solo si
  hace falta.
- **Menores:** la práctica común es publicar el nombre con la inicial del apellido (California obligó a hacerlo).
  Es una decisión de criterio.
- **Bronce:**
  - La WT usa dos bronces. Nuestro bronce único es decisión de Abel.
  - El investigador sugiere que sea configurable por torneo, por si otra federación lo pide.

### Las tres sesiones «Diseño:» (todo sin commitear, tests verdes en SQLite)

- **Modo caos** (`adoring-kilby-90b29a`): pruebas que juegan a ser un organizador desordenado (Hypothesis).
  - **Encontró bugs reales:**
    - Con Postgres y requests repetidos al mismo tiempo, `start` daba 500 (sorteaba dos veces), y el pesaje y
      `finish` se aceptaban dos veces.
    - Mover la fecha del torneo a otro año dejaba a los inscritos fuera de su división de edad.
  - **Arreglos:**
    - `SELECT … FOR UPDATE` en las acciones de estado, la inscripción, los rounds y el retiro.
    - 409 si la fecha pasa a otro año con inscritos.
  - No probado contra Postgres en esta revisión.
- **Pantalla pública** (`elated-borg-4d2ccd`): **ya implementa media «pantalla pública»**.
  - `Area` con nombre y color.
  - Cola manual por área (`PUT /areas/{id}/matches`).
  - Marcador en vivo: `PUT /matches/{id}/live` con el total del round; los puntos en vivo marcan el combate como
    «en curso».
  - `GET /tournaments/{id}/live` con ETag, y `/live/stream` con **SSE** para un solo proceso.
  - Todo aditivo. Tiene una migración nueva y 655 tests.
  - Le falta:
    - las fases de llamado, inspección y listo;
    - numeración, hora estimada y roles;
    - bloqueo en sus endpoints nuevos.
- **Simulador** (`heuristic-archimedes-bebc06`): juega torneos al azar por la API, con semilla reproducible, y un
  oráculo que no importa `app`.
  - No encontró bugs.
  - Solo toca tests y docs.
  - Pendiente: correrlo contra el servicio `dev` por HTTP.
- **Choques entre ellas:** solo de texto (DECISIONS, CHANGELOG, `matches.py`, conftest).
- **Orden de merge sugerido:** caos (arregla un 500 real), después la pantalla pública, y el simulador cuando
  convenga.

## 3. Razonamiento propio

1. **Todos coinciden: el día del evento va antes que Firebase.**
   - Lo dicen los dos PM, los dos críticos, los repos (6 de 9 tienen áreas) y la WT (sala de llamado e
     inspección).
   - El admin ya carga las inscripciones; lo que no existe es la operación en el gimnasio.
   - Lo único que puede cambiar ese orden es la fecha de la próxima Copa. Hay que preguntarla.
2. **La pantalla pública ya está hecha a medias** (sesión de diseño). Rehacerla sería tirar trabajo: la próxima
   versión parte de ese diseño (áreas, cola, marcador en vivo, ETag y SSE) y le suma lo que falta.
3. **Las fases del combate van en un campo aparte de `status`** (los dos PM coinciden). `status` dice el resultado
   y ya es contrato. Con las fases del usuario y la sesión de la pantalla:
   - `pending` (en cola) → `called` (llamado a inspección) → `inspected` (habilitados) → `ready` (listos) → en
     combate → finalizado.
   - «En combate» ya lo marca el marcador en vivo (`live_*`) o el primer round, y «finalizado» es el `status`
     final.
   - Solo hay que guardar `called`, `inspected` y `ready`. Así no se duplica el concepto.
4. **La WT confirma el modelo del retiro:**
   - Quien no pasó el pesaje se resuelve en la llave: es el walkover automático.
   - Quien pasó el pesaje y no se presenta al llamado: es el retiro.
   - Con las fases nuevas, «no se presentó tras 3 llamadas» es justo el retiro que ya existe.
5. **Hora estimada:**
   - Se calcula al leer, no se guarda: inicio del área + Σ duración de los combates anteriores de la cola.
   - Duración por defecto de 10 minutos (la WT da de 10 a 12), configurable.
   - Se corrige con los tiempos reales de inicio y fin, que conviene guardar desde ya.
   - Los byes y walkovers automáticos duran 0.
6. **Huecos reales que nadie tenía en el backlog:**
   - corregir un combate ya cargado (con bitácora);
   - empate en un round (hoy 422; la WT lo resuelve por superioridad);
   - lesión o retiro entre rounds;
   - motivo de la victoria;
   - roles para la mesa, el pesaje y la inspección (se pueden hacer sin Firebase);
   - «mis combates» por atleta o club;
   - un servidor que no se duerma el día del evento.
7. **Sobra o se posterga:**
   - fotos, foto de perfil, PDF adjunto: involucran menores y no hay pedido concreto;
   - editar un round suelto: lo reemplaza «corregir un combate»;
   - link al club: es del frontend;
   - acta en `.docx`: el frontend imprime con datos de la API;
   - ranking anual, offline completo y equipos.
8. **El bug de concurrencia que encontró el modo caos es real y está en producción.** Merece un parche (0.10.1)
   antes de lo nuevo.

## Decisiones del usuario (ronda 1)

- La próxima Copa es en unos 6 meses. Hay tiempo, pero igual se elige la propuesta A: el día del evento va antes
  que Firebase.
- Se integran las 3 sesiones «Diseño:». El modo caos y el simulador van en la 0.10.1. La pantalla pública es la
  base de la 0.11.0.
- La inspección se hace **en cada pelea y por atleta**: `inspected` se marca por atleta en ese combate, y `ready`
  se cumple cuando los dos lados están inspeccionados.

## Decisiones del usuario (ronda 2)

- **Duración:** 10 minutos por defecto, editable en `draft`, una sola por torneo. No por categoría (YAGNI). Los
  walkovers y los byes duran 0.
- **Áreas:** la asignación es automática al iniciar, y se numera por ronda. Después se puede editar.
- **Hora estimada:** parte de la hora de inicio del torneo y se corrige con los tiempos reales.
- **Nombres en la pantalla pública:** completos, como hoy.

## Decisiones del usuario (ronda 3)

- **Áreas flexibles:** se pueden crear, editar y borrar siempre. Si un área borrada tiene combates, estos pasan a
  las otras áreas. El orden de los combates siempre se puede editar.
- **Reparto:** cada categoría queda entera en un área, equilibrando la carga entre áreas.
- **Exhibición:** por defecto va al final de la cola, y el admin la puede mover.
- **«Mis combates»:** se agrega, público, por atleta y por club.

## Decisiones del usuario (ronda 4)

- **Borrar un área:** cada una de sus categorías pasa entera al área con menos carga.
- **Exhibición:** va al área que indique el `POST`; sin indicación, al área con menos carga.
- **Roles en la 0.12.0:** mesa, inspector y pesaje, con el login actual.
- **Round empatado:** se deja como está (422); la mesa carga la diferencia.

## Pedido de la sesión de la pantalla pública: SSE que escale

Hoy, ante cada commit, cada cliente conectado compara por su cuenta la foto vieja con la nueva. Con 300 espectadores
son 300 comparaciones iguales por punto, y en Render free (0,1 CPU) eso puede tardar de 0,5 a 1 s.

La propuesta:
- Calcular los eventos una vez por versión y compartirlos entre clientes, con una caché por torneo:
  `{(versión_previa, versión_nueva): eventos SSE ya serializados}`.
- Un cliente que quedó muy atrás recibe un snapshot completo.
- Opcional: despertar a los clientes con un evento de asyncio por versión, en vez de sondear cada 0,5 s. El aviso al
  event loop tiene que ser thread-safe; si complica, se queda el sondeo.
- Sin cambios de contrato.
- Verificación: la suite completa y una carga local (uvicorn a ~0,1 CPU, 300 clientes SSE, un punto por segundo).
  Objetivo: p95 < 1 s.

Quedó anotado en el BACKLOG, en la 0.11.0, como «SSE que escale».

## 4. Propuestas

**A. El día del evento en dos versiones (recomendada)**

| Versión | Contenido |
|---|---|
| 0.10.1 | Arreglos del modo caos (concurrencia y fecha a otro año) y el simulador en la suite. |
| 0.11.0 · Pantalla y cola | La pantalla pública de la sesión de diseño (áreas, cola, marcador en vivo, ETag y SSE) más: las fases `called`, `inspected` y `ready`; numeración; hora estimada calculada (10 minutos configurables); tiempos reales; bloqueo en los endpoints nuevos; «mis combates» por atleta o club. Compatible. |
| 0.12.0 · Mesa y correcciones | Roles (mesa, inspector, pesaje) con el login actual; corregir un combate con bitácora; empate por superioridad; lesión entre rounds; motivo de la victoria; datos para el acta. |
| 0.13.0 | Firebase e inscripción pública, con duplicados. |
| 0.14.0 | Poomsae, sobre las mismas áreas y la misma cola. |

**B. Plataforma primero** (solo si la próxima Copa está lejos, a más de 6 meses)

| Versión | Contenido |
|---|---|
| 0.10.1 | Igual que en A. |
| 0.11.0 | Firebase, roles e inscripción pública. |
| 0.12.0 | La pantalla y la cola de A. |
| 0.13.0 | Correcciones. |
| 0.14.0 | Poomsae. |

Tiene más riesgo de llegar a la Copa sin la operación del gimnasio.

**C. Todo el día del evento en una sola versión grande**

| Versión | Contenido |
|---|---|
| 0.10.1 | Igual que en A. |
| 0.11.0 | Pantalla, fases, hora, roles y correcciones, juntos. Un solo aviso grande a Kike. |
| 0.12.0 | Firebase. |
| 0.13.0 | Poomsae. |

Lleva más tiempo hasta tener algo usable en el gimnasio.

## Feedback de Abel (2026-12-03, notas a mano del usuario)

Pantalla y cola:
- Áreas-categorías: que el admin designe «infantiles en área 1, mayores en área 2», lo que diga, para no ir moviendo
  combates de a uno (UX).
- 10 min por combate (estimado): está bien.
- Áreas: depende del campeonato, a veces 3, a veces 1. Normalmente el club arma 2.

Mesa y roles:
- Roles: ¿premiación? (certificado, medalla), ¿acceso?, ¿depende?
- Mesa: trabaja con todas las áreas, una sola mesa.
- Mesa de control: llama a áreas; cada área tendría su propia mesa de control.
- Está bien que solo el admin pueda corregir. Tiempo máximo de corrección: 1 hora (¿configurable en draft?).

Cuentas:
- Que les envíe una copia de los inscritos (¿por correo?).
- Tal vez que el organizador pueda seguir editando después de cerrar inscripciones (porque siempre se equivocan).
- Quiere que llegue correo o notificación al atleta o tutor.
- Está bien que pueda retirar su inscripción, pero solo en el periodo de inscripción.
- Lo de pagos no importa.
- (Sin respuesta: inscripción inmediata o con aprobación.)

Poomsae:
- Más de una forma solo si hay empate. Los cinturones negros hacen 2 formas sí o sí.
- Solo cargar puntajes (el final).
- Las medallas sí suman al ranking.
- Los puntajes son específicos para saber si es oro; esto es cuando es uno solo. Los rangos, ajustables.

## Transcripción de los audios de Abel (2026-12-01, Whisper medium)

### WhatsApp Ptt 2026-12-01 at 20.07.22.ogg

Respecto a este robre, sí tengo unas observaciones en cuestión de lo de las áreas y categorías. No sé si se podría que el administrador, en este caso yo que manejo, pueda designar, por decirte, categorías infantiles, pelean en área 1, categorías mayores en área 2. O sea, no que el sistema directo lo sorte, sino que yo pueda poner eso. Que toda la categoría se pelea en área 1, por decirte. Sí, está bien lo que dice 10 minutos por combate, es un estimado, como dice en este documento, se va a ir actualizando conforme avance, no se retrasen los combates. Y en cuestión de las áreas, mucho depende del campeonato. A veces se arman 3 áreas, a veces se puede armar solo 1 área, depende del organizador del evento en este caso. Pero normalmente el club arma 2.

### WhatsApp Ptt 2026-12-01 at 20.14.12.ogg

En los roles faltaría el de la premiación Roderick, que por ejemplo puede acercarse el que es tercer y cuarto lugar y han perdido su pelea y pueden recibir ya sea su certificado o su medalla, una vez pelean si pierden tienen acceso a recibir cierta cosa dependiendo que tan amplia es su llave, faltaría ese rol. Cuestión de la mesa de inspección trabaja con todas las áreas. Hay una mesa de inspección y todos los competidores de todas las áreas tienen que pasar por ahí. Eso, luego está el de la mesa de control que dice que es quien los llama ya al área y cada área tiene su propia mesa de control, o sea ahí tendríamos que incluir tal vez dos o tres dependiendo de cuantas áreas van a hacer. Y en cuestión de quien puede corregir está bien solo el organizador que pueda corregir esas cosas y que un tiempo máximo de una hora, no, 30 minutos lo podemos poner porque puede haber algún reclamo de algún jefe de Kwan que se tiene que hacer en cierto tiempo y ahí se puede revisar y hacer la corrección. Se puede permitir cualquier cambio hecho por el organizador.

### WhatsApp Ptt 2026-12-01 at 20.18.52.ogg

De ésta sí está bien, Rodríguez, de que cada instructor puede crear su cuenta, con su propio correo, todo. Tal vez que les envíe una misma copia de su lista de inscritos, una vez cierre la fecha de inscripción a cada persona que ha creado su cuenta. Cuántos atletas ha metido, en qué categorías, modalidades y todo eso. La lista de clubes, eso está súper. Luego el sistema... Sí, está bien. Tal vez agregar, porque siempre hay algún error, una vez cierran las inscripciones, que el organizador, una vez cierran las inscripciones, pueda seguir editando a cualquier atleta. Porque siempre hay algún errorcito, que se equivocaron en género, que se equivocaron en su grado, etc. Que el organizador pueda corregir esas cosas todavía. Sí, que el atleta quede directamente inscrito. Pero sí, tal vez que llegue igual una notificación al organizador, o correo, o algo así, de cada cuenta a su lista. Sí, la cuenta puede retirar a su propio atleta. Está bien, pero dentro del periodo de inscripción. Lo que hay que registrar quién pagó la inscripción, eso no hay problema. Una vez cierran las inscripciones, el instructor ya directamente con el organizador lo hace.

### WhatsApp Ptt 2026-12-01 at 20.22.57.ogg

En cuestión de este, Rodri, está súper bien. Aquí, el competidor puede hacer más de una forma, sí puede llegar a hacer en caso de que uno haya un empate. Tienen que hacer otra forma, ya. O en caso de los que son cinturones negros, que sí o sí ejecutan dos formas. En cuestión de que se carga el puntaje final, sí se carga directo el puntaje final porque el sistema de pulsadores que tenemos del club directo vota el puntaje final de cada atleta. Ya promediado con el puntaje de cada juez en cuestión de que hagan dos formas, de que tengan su forma de desempate, etc. El sistema de pulsadores ya saca el puntaje final, así que solo ese puntaje se tendría que cargar, ya. Y las medallas de poomsae suman al ranking de clubes, sí, el mismo puntaje, oro, plata o bronce. En cuestión de que esto de poomsae haya un solo competidor en una categoría de poomsae, tiene cierto puntaje específico para obtener, ya sea oro, ya sea plata o ya sea bronce. No es como en combates que si queda solo es directo oro, sino que tiene que ejecutar su forma y tiene cierto puntaje específico para obtener el oro, la plata o el bronce. Eso tal vez puede ser ajustable, editable por el organizador porque, bueno, conforme cambia el reglamento, ese puntaje va variando. Depende de cómo lo actualizan todos. Siempre llega a cambiar el puntaje para una categoría solo.


Mensajes escritos después: premiación = al terminar su pelea, cada competidor pasa por la mesa de premiación a recibir medalla o certificado; la persona encargada ve qué lugar tiene cada uno y marca lo entregado. Solo el admin crea torneos.
