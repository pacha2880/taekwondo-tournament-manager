# Backlog

Lo aceptado y ordenado en versiones. Las versiones ya liberadas están en [`CHANGELOG.md`](../CHANGELOG.md).

## Cómo se usa

- **Notion, [Pedidos e ideas](https://app.notion.com/p/542c165c4b604d2aa3901cd55d86d24c):** pedidos del cliente e
  ideas por decidir, con el texto original de cada reunión. Lo leen el cliente y el equipo del frontend.
- **Este archivo:** solo lo aceptado, en versiones y con el detalle técnico. Cada ítem enlaza a su fila de Notion;
  la fila pasa a «Aceptado» y anota la versión. El texto no se copia de un lado al otro.
- **[`DECISIONS.md`](DECISIONS.md):** el porqué de cada decisión técnica.

Reglas de cada versión: `pytest` en verde (SQLite en local; Postgres lo corre el CI del PR); migraciones según
[`.claude/rules/migraciones.md`](../.claude/rules/migraciones.md); los cambios incompatibles de la API se juntan en la versión, y cada cambio de la API se le avisa al frontend externo
en Notion apenas llega a `dev` (después del push; ver la skill `commit`). **Solo API:** la interfaz es el frontend externo.

## 0.10.1 — Arreglos de concurrencia y simulador

Integra dos sesiones de diseño que están sin commitear en sus worktrees (refinamiento del 2026-12-01).

- [ ] **Concurrencia** (worktree `adoring-kilby-90b29a`, «modo caos»):
  - Problema: con Postgres y requests repetidos a la vez, `start` respondía 500 (sorteaba dos veces), y el
    pesaje y `finish` se aceptaban dos veces.
  - Arreglo: `SELECT … FOR UPDATE` en las acciones de estado, la inscripción, los rounds y el retiro.
  - Con inscritos, la fecha del torneo no puede pasar a otro año (409).
  - Incluye las pruebas de caos (Hypothesis), que quedan fuera de la suite diaria.
- [x] **Simulador de torneos** (`tests/simulation/`, guía en su `README.md`):
  - Juega torneos al azar por la API, con semilla reproducible y un oráculo que no importa `app`.
  - Solo toca tests y docs. La suite diaria corre la semilla 1 y las de regresión; el CI, 100 semillas (`SIM_SEEDS`).
  - [ ] Pendiente: correrlo contra el servicio `dev` por HTTP.

## 0.11.0 — Pantalla pública y cola del día del evento

El día del evento va antes que Firebase (refinamiento del 2026-12-01; el porqué está en `DECISIONS.md`).

Parte de la sesión de diseño de la pantalla pública (worktree `elated-borg-4d2ccd`), que ya trae:
- áreas y cola manual;
- marcador en vivo, **que se quita al integrarla**: la mesa carga cada round al terminarlo;
- `GET /tournaments/{id}/live` con ETag y `/live/stream` con SSE.

A eso le suma lo que falta. Todo es aditivo: el `status` del combate no cambia. Lo que ve Abel está en
[`para-abel/pantalla-publica-y-cola.md`](para-abel/pantalla-publica-y-cola.md).
[Notion](https://app.notion.com/p/424fae3be03b816cb6b4d0d4ac47579e)

- [ ] **Áreas de competición** (nombre y color), flexibles en cualquier estado del torneo: crear, editar y borrar.
  - Un torneo nuevo arranca con 2 áreas (Abel: según el campeonato hay 1 a 3; el club suele armar 2).
  - Borrar un área con combates pendientes pasa cada categoría entera al final del área con menos carga, en el
    mismo orden.
  - Un combate en curso impide borrarla (409).
- [ ] **Área de cada categoría**, la elige el admin (pedido de Abel: «infantiles en el área 1, mayores en el 2»,
      sin mover combates de a uno):
  - La categoría tiene un área. Se asigna de a muchas: por división de edad, por género o categorías sueltas.
  - Cambiar el área de una categoría con combates pendientes los pasa al final de la nueva área, en el mismo orden.
- [ ] **Reparto al iniciar**:
  - Cada categoría pelea entera en su área. Las que no tienen área se reparten solas, equilibrando la cantidad de
    combates entre áreas.
  - Dentro del área, los combates se ordenan por fase de la llave: los de la primera fase de todas sus categorías,
    después los de la siguiente, hasta las finales (no categoría por categoría).
  - Después el admin mueve combates entre áreas y reordena la cola. Reordenar reemplaza de una vez el orden de un
    área, con bloqueo.
- [ ] **Exhibición en la cola**: una llave de exhibición nueva va al final del área que indique el `POST`
      (`area_id`); sin él, al final del área con menos carga. El admin la puede mover.
- [ ] **Fases del combate**, en un campo aparte de `status`:
  1. `pending`: en la cola.
  2. `called`: llamado a la mesa de inspección, que es una sola para todas las áreas. El inspector marca a cada lado
     (rojo y azul) como inspeccionado.
  3. `ready`: se cumple solo cuando los dos lados están inspeccionados; nadie lo marca.
  4. En combate: desde el primer round cargado. No hay botón «iniciar» por ahora.
  5. Terminado: el `status` final.

  Quien pasó el pesaje y no se presenta al llamado es el retiro de la 0.10.0 (WT, Art. 16).
  [Notion](https://app.notion.com/p/415fae3be03b8180a362fde6c857ac45)
- [ ] **Hora estimada** de cada combate, calculada al leer (no se guarda):
  - Parte de la hora de inicio de los combates, un campo nuevo del torneo editable hasta iniciarlo, y suma la
    duración de los combates anteriores de su área.
  - La duración es una por torneo: 10 min por defecto, editable en `draft`. Los byes y walkovers duran 0.
  - Se guarda la hora real de fin de cada combate (al cargar su último round o su resultado). Lo que sigue en el área
    se recalcula desde ahí. No hay hora real de inicio, porque no hay botón «iniciar».
- [ ] **«Mis combates»**, público: los combates de un atleta y los de un club, con área, número, hora estimada, fase y
      resultado. Sin datos sensibles; los nombres van completos, como en el resto de lo público.
- [ ] La cola es solo de combates: poomsae no entra (la categoría entera se hace de una vez).
- [ ] **SSE que escale** (pedido de la sesión de la pantalla pública):
  - Los eventos del stream se calculan una vez por versión y se comparten entre clientes. Van en una caché chica
    por torneo: `{(versión_previa, versión_nueva): eventos ya serializados}`.
  - Un cliente que quedó muy atrás recibe un snapshot completo.
  - Opcional: un evento de asyncio por versión en vez de sondear cada 0,5 s. El commit ocurre en el threadpool, así
    que hay que avisar al event loop de forma thread-safe; si complica, se queda el sondeo.
  - Sin cambios de contrato.
  - Verificar con carga local: uvicorn limitado a ~0,1 CPU, 300 clientes SSE y un punto por segundo. Objetivo:
    p95 < 1 s del punto al cliente.
- [ ] El bloqueo de filas de la 0.10.1 en todos los endpoints nuevos que revisan el estado antes de escribir.
- [ ] Operación del día del evento, sin código: el servicio de producción no puede dormirse (plan pago de Render ese
      día, o un ping).

## 0.12.0 — Mesa, roles y correcciones

Lo que ve Abel está en [`para-abel/mesa-roles-y-correcciones.md`](para-abel/mesa-roles-y-correcciones.md).

- [ ] **Roles** con el login actual, sin Firebase. Los usuarios los crea el admin, y se guardan en una tabla de
      usuarios independiente de quién emite el token. Un usuario puede tener varios roles (por ejemplo, inspector y
      pesaje). Cada acción queda con el usuario que la hizo. [Notion](https://app.notion.com/p/415fae3be03b8164b7b5e59d660226c7)
  - **Mesa de control:** una por área (Abel). Llama a los atletas al área y carga rounds y retiros. El rol no se
    ata a un área: cualquier mesa de control opera cualquier área y el frontend filtra (YAGNI).
  - **Inspector:** la mesa de inspección, una sola para todas las áreas. Marca a los inspeccionados.
  - **Pesaje:** solo el pesaje.
  - **Premiación:** ve el lugar de cada competidor en cuanto queda eliminado (1, 2, 3, 4, 5–8…) y marca que ya
    recibió lo suyo (medalla o certificado; qué se entrega lo decide la persona). Podio y ranking no cambian.
  - El admin puede todo. Solo el admin crea torneos.
- [ ] **Corregir un combate ya cargado** (rounds o ganador), solo el admin, con bitácora (quién, cuándo y el valor
      anterior). Reemplaza a «editar un round».
  - Hasta 30 minutos después de cargado el resultado (Abel: es el plazo de los reclamos del jefe de Kwan). El plazo
    es un campo del torneo, 30 min por defecto, editable en `draft`. Pasado el plazo, 409.
  - Si cambia el ganador, la llave se corrige sola mientras el combate siguiente no se haya peleado; si ya se peleó,
    409.
- [ ] **Lesión o abandono en medio del combate** (hoy el retiro exige cero rounds): los rounds cargados quedan y gana
      el rival. Y **motivo de la victoria**, lo mínimo: puntos, retiro o descalificación.
- [ ] Datos para el acta imprimible: el frontend imprime; la API no genera `.docx`.
- Un round empatado sigue rechazándose (422): la mesa carga la diferencia (decisión del 2026-12-01).

## 0.13.0 — Cuentas e inscripción pública

El login actual convive con Firebase: lo siguen usando el admin y el equipo del evento (0.12.0); Firebase es para las
cuentas de instructores, padres y atletas. Sin cambio incompatible para el frontend. Lo que ve Abel está en
[`para-abel/cuentas-e-inscripcion.md`](para-abel/cuentas-e-inscripcion.md).

- [ ] **Cuentas con Firebase Auth** (crear cuenta con correo e iniciar sesión). La API verifica el token de
      Firebase. Los roles (admin, competidor y los de la 0.12.0) se guardan en nuestra base.
      [Notion](https://app.notion.com/p/415fae3be03b818d925eff564e07b1e8)
- [ ] **Una cuenta maneja uno o varios atletas**: el instructor de un club con todos sus alumnos (lo más común, según
      Abel), un padre con sus hijos o el propio atleta.
  - La cuenta crea y edita sus atletas con la misma regla que el admin (retiro confirmado de las categorías donde ya
    no encaja). Ve solo los suyos.
  - Si el CI ya existe, la API lo rechaza con un mensaje para pedírselo al organizador, y el admin vincula ese
    atleta a la cuenta. Nunca se reclama solo con el CI.
- [ ] **Inscripción pública**: con inscripciones abiertas, la cuenta elige entre las categorías en las que encaja el
      atleta (0.8.0). Queda inscrito al enviarla, sin aprobación. La cuenta retira a su atleta solo mientras sigan
      abiertas. El admin sigue inscribiendo a los atletas sin cuenta.
- [ ] **El admin corrige hasta iniciar**: después del cierre y durante el pesaje, el admin puede editar cualquier
      atleta (género, grado…), inscribir, retirar y cambiar de categoría, porque «siempre hay algún error». Al iniciar
      (sorteo) se congela. Revisar qué permite hoy en `weigh_in`.
- [ ] **Correo al cerrar inscripciones** con [Brevo](https://www.brevo.com) (300 por día gratis): cada cuenta recibe
      su lista de inscritos (atletas, categorías y modalidades) y el organizador una copia de cada lista. Sin correo
      por cada inscripción. Los correos de Firebase (verificación, contraseña) van aparte.
  - Sale en el momento en que vence la fecha límite, sin cron: un vigilante dentro del proceso revisa cada minuto
    los torneos vencidos sin enviar, y cualquier request a un torneo vencido también lo dispara (por si el servicio
    estaba dormido). Una sola vez por torneo.
  - Sin la clave de Brevo en el entorno, los correos quedan en una bandeja que ve el admin, sin enviarse.
- Pagos: no se registran (Abel: después del cierre, el instructor lo arregla con el organizador).
- [ ] **Club de una lista**: el competidor elige entre los clubes existentes; si el suyo falta, lo crea el admin.
- [ ] **Atletas duplicados sin CI**: el sistema avisa al cargar uno parecido, sin bloquear; el admin corrige los
      casos raros. El criterio de «parecido» se define acá.

## 0.14.0 — Poomsae y las dos modalidades

- [ ] **Poomsae**:
  - Lo que ve Abel está en [`para-abel/poomsae.md`](para-abel/poomsae.md).
  - Categorías por grado, edad y género, sin peso.
  - Categorías sin llave: una lista con el puntaje de cada competidor (hasta 4 decimales), ordenada por puntaje.
  - Se carga solo el puntaje final: el sistema de pulsadores del club ya lo promedia entre jueces, con las 2 formas de
    los cinturones negros y la forma de desempate.
  - No hay empates: un puntaje igual a otro de la misma categoría se rechaza (422), y la mesa carga el que salió del
    desempate.
  - Un competidor solo en su categoría no es oro directo: necesita un puntaje mínimo para oro, plata o bronce. Los
    mínimos son por grupo de grado, editables en `draft` (cambian con el reglamento). Abajo del de bronce, sin
    medalla.
  - Las medallas suman al ranking de clubes con los mismos puntos que en combate.
  - Modelo de resultado propio; no se reusan `Match` ni `RoundScore`.
  - No entra a la cola de combates: la categoría entera se hace de una vez, en el área que le asigne el admin.
  - [Notion](https://app.notion.com/p/415fae3be03b81a9b769d4ac7a91532d)
- [ ] **Inscribirse en kyorugi y en poomsae** del mismo torneo: la regla «un atleta, una categoría por torneo» pasa
      a ser por modalidad.

## Más adelante / sin versión

- [ ] **Foto de perfil** en Cloudflare R2: la base guarda la clave, se sube con una URL firmada, y la ven la cuenta
      y el admin. Salió de la 0.11.0: involucra menores y no hace falta para el ciclo.
      [Notion](https://app.notion.com/p/415fae3be03b81f9aca6fe1b1d8f62f8)
- [ ] Reglamento público en la vista de visitantes.
      [Notion](https://app.notion.com/p/415fae3be03b814682eec3c95ba1dd9b)
- [ ] Fotos del torneo (sin definir; involucra menores y consentimiento).
      [Notion](https://app.notion.com/p/415fae3be03b81a085b8d1443e8cbcfd)
- [ ] Adjuntar un PDF a la inscripción (el formulario del WordPress lo pide para Festival y poomsae). Se reevalúa
      con las cuentas.
- [ ] Endpoint que junte la página de detalle de categoría (categoría, inscritos y llave en un request), si el
      frontend externo lo pide.
- [ ] `POST /tournaments/{id}/start` más rápido, si molesta: `close_weigh_in` (`app/services/registrants.py`) carga
      atleta, club y categoría de a una inscripción (~1.000 consultas con 300 inscritos, unos segundos en Neon).
- [ ] Ideas del refinamiento del 2026-12-01, todavía sin pedido:
  - seeding por ranking;
  - bronce doble configurable (WT usa dos);
  - protestas;
  - check-in de llegada al gimnasio;
  - guardar quién pesó y cuándo;
  - duplicar un torneo;
  - exportar todo a CSV como respaldo ante un corte de internet.

## Preguntas abiertas para Abel

Las de los documentos de [`para-abel/`](para-abel/) las respondió el 2026-12-01 (audios) y ya están en cada versión.
Ninguna pendiente.

## Descartado

- **Inscripción por planilla Excel** (era la 0.9.0): Abel prefiere que cada uno se inscriba con su cuenta.
  [Notion](https://app.notion.com/p/415fae3be03b813eac58feed16593865)
- **Estatura mínima y máxima en la categoría** (era la 0.8.0): las categorías nunca se dividen por estatura.
- **Grados editables** (era la 0.8.0): los grados son fijos; lo editable son los grupos.
- **Plantillas de categorías editables con nombre** (era la 0.8.0): alcanza con la Copa Diamante fija, que cada
  torneo ajusta con el `PUT` de la estructura.
- **Fusionar categorías de peso contiguas** (Art. 6.1.1 de WT): la categoría de un solo inscrito queda campeón sin
  pelea.
- **Integración con el WordPress del club**: los dos sistemas quedan separados.
- **Editar un round suelto**: lo reemplaza «corregir un combate» con bitácora (0.12.0).
- **Acta en `.docx` generada por la API**: la API da los datos y el frontend imprime.
- **Link al sitio del club en la vista pública**: es configuración del frontend, no de la API.
- **Duración del combate por categoría** (refinamiento del 2026-12-01): una sola por torneo alcanza (YAGNI).
