# Postura C: a Cloudflare Workers, sin reescribir las reglas

**Tesis.** La API sigue siendo el FastAPI de hoy, sobre Python Workers; un Durable Object chico en TypeScript lleva la pantalla en vivo y Neon queda donde está. El motivo no es velocidad: conviene una plataforma que no duerma ni tenga un proceso único que se atasque.

**Por qué esta forma.** Rust y TypeScript obligan a reescribir 7.550 líneas de reglas, y `sqlx` no compila para Workers [medido, `hechos.md` y `plataformas.md`]. Containers conserva todo, pero cuesta unos 11 USD y no deja elegir la región [leído, `plataformas.md`]. Python conserva el contrato de Kike y las pruebas.

## Plan

1. **Preparar en Render.** Limitar los pedidos en vuelo, pagar Starter para el próximo torneo y bajar la memoria de argon2, rehaciendo cada hash al iniciar sesión.
2. **Ensayo.** Worker en `aws:us-east-2`, contra una rama de Neon. `app/database.py` crea hoy el motor al importar; pasaría a una conexión por pedido, porque [Cloudflare pide crear el cliente dentro del pedido](https://developers.cloudflare.com/hyperdrive/concepts/connection-lifecycle/) [leído]. Hyperdrive va sin caché y psycopg sin sentencias preparadas con nombre, que [podrían no funcionar](https://developers.cloudflare.com/hyperdrive/concepts/how-hyperdrive-works/) con él [leído].
3. **Lecturas.** El Worker atiende los `GET` comunes y reenvía el resto a Render. Kike cambia solo `API_URL` (`src/lib/api/client.ts`) [leído].
4. **Escrituras y `/live`, juntas.** `_bump_version` (`live_board.py`) cuenta los commits en la memoria de Render: si se escribiera desde otro lado, su pantalla quedaría vieja [leído].

**En vivo.** Hay un objeto por torneo. Tras cada commit la API le avisa; él pide la foto y reparte los mismos eventos SSE. Con público, también revisa cada pocos segundos, por si se pierde un aviso.

**Correos.** Una alarma en cada cierre, y un cron por hora de respaldo, llaman a una ruta interna que ejecuta `run_once`; Render queda con `CLOSING_EMAILS_WATCHER=off`. Si los dos coincidieran, `queue_closing_emails` bloquea el torneo y `send_pending` usa `skip_locked`: no deberían duplicarse envíos [leído].

**Migraciones.** Alembic corre en GitHub Actions antes del despliegue, por conexión directa a Neon.

**Bloqueos.** Hay nueve `with_for_update` en `app/services` [leído]. Hyperdrive [retiene la conexión hasta terminar la transacción](https://developers.cloudflare.com/hyperdrive/concepts/how-hyperdrive-works/) [leído], así que `lock_and_reread_or_404` debería servir igual [supuesto]. La documentación no dice qué pasa si el Worker muere a mitad de una transacción; pondría `SET LOCAL idle_in_transaction_session_timeout` y lo probaría matándolo.

**Vuelta atrás.** Render sigue desplegado sobre la misma base hasta pasar un torneo real. Volver es restaurar `API_URL` y encender su vigilante. Funciona porque las migraciones solo agregan (`DECISIONS.md`) [leído]. No se cambia nada la semana de un torneo.

## Costo mensual

- **Workers Paid: 5 USD.** Peor día, 10 horas rehaciendo la página cada 2 s: 18.000 cargas × 61 pedidos = 1,1 M, de 10 M incluidos. La CPU sería 8 a 15 M de ms según lo medido en nativo; si WebAssembly la triplica [supuesto], 24 a 45 M, con 30 M incluidos: hasta 0,30 USD más.
- **Durable Object: 0.** Diez horas son 4.500 GB-s de [400.000 incluidos](https://developers.cloudflare.com/durable-objects/platform/pricing/) [leído].
- **Neon: 0 si duerme.** Consultar cada minuto, como hace `watch`, lo mantendría despierto: 182 CU-hora, y el plan gratis da [100](https://neon.com/docs/introduction/plans) [leído, cálculo propio]. La alarma lo evita. Render Starter tendría el mismo problema.
- La convivencia suma 7 USD de Render.

## Qué gana cada uno

- **Público y Abel:** desaparece la espera de 23 a 38 s [medido]. Queda un arranque en frío [publicado de 1,03 s](https://blog.cloudflare.com/python-workers-advancements) con menos paquetes que los nuestros [leído].
- **Mesa de control:** las lecturas del público dejan de competir por un proceso y un pool únicos [supuesto hasta repetir `estancamiento.py`].
- **Kike:** el mismo contrato.
- **Pacha:** no mantiene dos lenguajes para las reglas.

## Riesgos

- **Memoria, el mayor.** El límite es [128 MB por isolate](https://developers.cloudflare.com/workers/platform/limits/) [leído]. Importar la app ocupa 86 MB nativos y un hash de argon2 (`team.py`, 64 MiB) lleva el pico a 159; con 19 MiB queda en 105 [medido]. En WebAssembly puede variar.
- Python con Hyperdrive tiene tres meses y nadie aquí lo ha corrido.
- Cambian Python (3.10 a 3.14) y varias versiones fijadas.

## Qué no resuelve

No arregla las consultas por fila ni las 58 llamadas de la página. Tampoco acerca nada a Bolivia, porque llama Vercel. El sueño se cura con 7 USD en Render y el atasco con un límite de pedidos: la ventaja de C sobre ese arreglo es operativa, no dramática.

## Qué me haría abandonarla

- Superar 128 MB en el simulador o al iniciar sesión.
- Una sola carrera de Postgres que falle a través de Hyperdrive, o un bloqueo que sobreviva a un Worker muerto.
- Un arranque en frío mayor de 3 s, o una llave más lenta que en Render Starter.
- Que Render Starter, con el atasco corregido, pase un torneo real sin incidentes: entonces mudarse ya no compra casi nada.
