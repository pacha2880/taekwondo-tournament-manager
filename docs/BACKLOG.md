# Pendiente

Solo lo que falta hacer o decidir. Al terminar algo se borra de acá: lo que cambió va a `CHANGELOG.md` y el porqué, a
[`DECISIONS.md`](DECISIONS.md). Los pedidos del cliente sin aceptar viven en Notion,
[Pedidos e ideas](https://app.notion.com/p/542c165c4b604d2aa3901cd55d86d24c).

## Para publicar la 0.11.0 a 0.14.0

Todo está en `dev` y falta la versión (`/release`), el merge a `main` y, antes del próximo torneo, un plan de Render que no
se duerma y tenga 0,5 CPU o más.

## Reglas del torneo en duda

Hoy funcionan como dice cada línea. Son decisiones de Pacha o de Abel; ninguna está tomada. **A** cambia resultados o
bloquea un torneo real, **M** molesta, **B** es menor.

### Medallas y ranking

- **A · Un oro sin pelear vale 7 o 1 según cuántos se inscribieron.** Un inscrito que nunca viene arma una llave y
  convierte 1 punto en 7. Propuesta: sortear solo si hay 2 o más habilitados, o dar puntos de oro solo a quien peleó o
  ganó por retiro.
- **A · El ranking usa el club actual del atleta.** Cambiarlo reescribe torneos terminados, y una cuenta puede hacerlo en
  pleno torneo. Propuesta: guardar el club en la inscripción y rechazar el cambio (409) desde el pesaje.
- **A · Festival suma 7 puntos por niño inscrito, venga o no.** Un club con 30 niños le gana a uno con 4 campeones.
  Propuesta: marcar asistencia en el pesaje y confirmar el 7 con Abel.
- **M · Los clubes se separan solo en la primera ronda y los pases directos van al club más grande.** Lo habitual es
  separar por mitades y cuartos y dar los pases al azar.
- **M · El descalificado por conducta con rounds cargados puede llevar medalla.** WT distingue perder por faltas de ser
  expulsado. Propuesta: un motivo «expulsión» que lo saque del podio.
- **B · El último desempate del ranking es el nombre del club.** Mejor, posición compartida.

### Día del evento

- **A · `finish` corta el plazo de reclamos de las finales.** Se puede finalizar 2 minutos después de la última.
  Propuesta: 409 mientras un resultado siga dentro de `correction_window_minutes`, salvo que se fuerce.
- **M · Después de `start` no se corrige una categoría equivocada,** y la inspección es donde se descubre. Propuesta: mover
  al atleta y volver a sortear mientras nadie haya peleado en esa llave.
- **M · Un round empatado obliga a falsear el marcador (422).** Propuesta: aceptarlo con `decided_by: superiority`.
- **M · Poomsae y Festival no ocupan tiempo de área:** las horas estimadas quedan adelantadas y un atleta puede ser llamado
  a la vez en dos áreas.
- **B · Un combate siguiente cerrado por walkover automático impide corregir el anterior.**
- **B · Un torneo terminado acepta cambiar fecha (mismo año) y lugar.**
- **B · Solo hay torneos de un día y con un solo pesaje.**

### Inscripciones, cuentas y menores

- **M · El peso declarado es uno por atleta:** con dos torneos abiertos, cambiarlo por uno mueve la inscripción del otro.
- **M · Vincular un atleta lo pasa de cuenta sin avisar** a la anterior, que pierde el acceso a los datos de su hijo.
- **B · Editar a un atleta cambia lo que muestran sus torneos terminados.**
- **B · Nombre completo, club y «descalificado» de menores son públicos.** Revisarlo contra la ley boliviana.
- **B · Poomsae tiene un solo puntaje, sin rondas de corte ni orden de salida,** y corregirlo a `null` y volver a cargarlo
  reinicia el plazo de corrección.

## Funciones pedidas o útiles

- Foto de perfil en Cloudflare R2, visible para la cuenta y el admin
  ([Notion](https://app.notion.com/p/415fae3be03b81f9aca6fe1b1d8f62f8)).
- Reglamento público ([Notion](https://app.notion.com/p/415fae3be03b814682eec3c95ba1dd9b)).
- Fotos del torneo, con consentimiento de los menores
  ([Notion](https://app.notion.com/p/415fae3be03b81a085b8d1443e8cbcfd)).
- PDF adjunto a la inscripción, como en el formulario del WordPress.
- Un endpoint con categoría, inscritos y llave juntos, si Kike lo pide.
- Sin pedido: cabezas de serie por ranking, protestas, check-in de llegada, quién pesó y cuándo, duplicar un torneo,
  exportar todo a CSV por si se corta internet.

## Deuda técnica

- Nadie avisa si el servidor se cae: las alertas salen del mismo proceso. Falta que algo externo consulte `/health`; con el
  plan gratis lo mantendría despierto y gastaría sus horas, así que va junto con el plan pago.
- `start` y `eligible-athletes` consultan o filtran de a uno: unos segundos en Neon con 300 inscritos.
- `alembic check` falla en SQLite por los enums; es de SQLite y el CI lo corre en Postgres.
- Sin prueba: que un torneo que falla no frene los correos de los demás (`closing_emails.run_once`), los errores de
  cabecera de `firebase_auth` y los 404 tras un bloqueo.
- El simulador de cuentas modela una sola inscripción por atleta, de combate; la de poomsae la cubren el de modalidades
  y los tests de la API. Falta también correr el simulador por HTTP contra `dev`.
