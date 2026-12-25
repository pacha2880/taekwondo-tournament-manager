# Postura C2: Cloudflare, pero solo por delante

## Tesis

La carga que ahoga al servidor son lecturas públicas repetidas de datos que casi nunca cambiaron. Un Worker con un Durable Object guarda la última foto de cada respuesta pública y la renueva **cuando FastAPI avisa un cambio**, no cada 2 s. Las escrituras y las reglas siguen en Render, y si Render cae el público sigue viendo el torneo.

## Lo que medí

Un Worker de 104 líneas en `wrangler dev` y unas 35 en una copia de `servidor.py` que avisan tras el `commit`. Python con 0,5 CPU y límite de 12, base a 2,4 ms, `mesa.py` copiado, 80 rounds, dos corridas [M]:

| Página pública | p95 al guardar | Lecturas que llegan a Python |
|---|---|---|
| Nadie mira | 70 y 78 ms | 0 |
| Directa | 699 y 607 ms | 1.503 y 1.440 |
| Borde, caché de 2 s | 96 y 107 ms | 633 y 629 |
| **Borde con aviso** | **85 y 90 ms** | **139 y 140** |
| Resumen en Python | 68 y 73 ms | 57 y 57 |

Matar Python, con 100 pantallas SSE por cada lado, dos corridas [M]:

- Directo: 0 pantallas vivas y `ConnectError`. Por el borde: 100 vivas y 60 de 60 respuestas con 200, en 0,7 s.
- Borde reiniciado con Python muerto: 60 de 60, desde su SQLite.
- Python colgado y todo vencido, el peor caso: 6,3 s.
- Un round llega a las 100 pantallas en 0,4 s; directo, 0,3 s.

Es local: no mide la red ni la CPU facturada de Cloudflare.

## Por qué un Durable Object

- KV gratis da [1.000 escrituras al día](https://developers.cloudflare.com/workers/platform/pricing/) [L].
- La Cache API [no se replica entre centros ni admite `stale-if-error`](https://developers.cloudflare.com/workers/runtime-apis/cache/) [L].
- [Workers Cache](https://developers.cloudflare.com/workers/cache/configuration/) sí lo admite y purga por etiqueta [L]. Más simple, pero sin SSE.

## ¿Vercel no hace ya lo mismo?

Menos de lo que parece. Next dice que en serverless las entradas de `use cache` [«typically don't persist across requests»](https://nextjs.org/docs/app/api-reference/directives/use-cache) [L]. Cuánto acierta la de Kike, no se sabe [S]. Además, `load` en `public.ts` guarda el error en lugar de conservar el último dato bueno [C].

Kike podría usar `use cache: remote`, etiquetas y vencimiento largo, y tendría buena parte de esto. Hobby da [200.000 escrituras al mes](https://vercel.com/docs/caching/runtime-cache) y al pasarse se pausa [L]: 60 entradas cada 2 s lo agotan en 1,9 horas (cuenta). No sé qué plan tiene [S].

## Plan, en orden

1. En Render, pase lo que pase: límite de pedidos y plan Starter. El admin no pasa por el borde.
2. Aviso tras el `commit`, con las categorías tocadas y un secreto. Si se pierde, el respaldo renueva a los 60 s.
3. Worker con lista cerrada de rutas públicas. Rechaza `Authorization`. Pide a Render de a 3.
4. Kike da a `public.ts` un cliente con otra URL; login y admin siguen directo a Render. Mismo contrato.
5. Una ruta que junta la página: 1 pedido en lugar de 60; 47 KB en 14 ms [M].
6. SSE directo del navegador al borde, cuando `/live` esté publicado.

**Vuelta atrás:** Kike restaura la URL y redespliega.

## Costo

5 USD al mes, además de Render. El [plan gratis](https://developers.cloudflare.com/workers/platform/pricing/) da 100.000 pedidos diarios [L]: sin el paso 5, 60 cada 2 s lo agotan en 56 minutos. Con él, 500 personas cada 5 s, sin aciertos en Vercel, son 2,9 millones en 8 horas y cuestan unos 0,30 USD más (cuentas).

## Qué gana cada uno

- **Mesa:** el público casi deja de frenarla.
- **Público:** ve el torneo aunque Render caiga.
- **Kike:** un cliente y, después, una llamada en lugar de 60.
- **Abel:** un reinicio casi no se nota en las gradas.
- **Pacha:** conserva Python.

## Riesgos

- **Menores.** Quedarían nombre, club, resultado y «descalificado», que ya son públicos; nunca CI, nacimiento ni kilos. Aun así es **otra copia**, en EE. UU. Hay que borrarla días después del torneo y poder purgarla a mano.
- **Foto vieja que parece viva.** El borde manda la edad; Kike tiene que mostrarla.
- **Aviso incompleto.** Ese cambio se ve hasta 60 s tarde.
- Otro proveedor que puede fallar.

## Qué no resuelve

Con Render caído, la mesa **no guarda**. Tampoco arregla el admin, los viajes a la base ni el vigilante que agota Neon. Si solo importa la velocidad, **el resumen en Python gana**, sin proveedor nuevo. Cloudflare se justifica por la caída.

## Qué me haría abandonarla

- Que a Abel no le importe esa caída.
- Que Vercel ya absorba casi todo: se ve contando pedidos en Render una semana.
- Que Kike conserve la última foto en Vercel, dentro de su plan.
