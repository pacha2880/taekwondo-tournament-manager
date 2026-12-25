# Réplica B

**[M-B]** medido por mí en la copia local · **[L-B]** leído por mí en código, historial o documentación.

## Primero, mi deuda: qué habría evitado Rust

Leí los 50 commits `fix:` desde octubre [L-B; clasificación mía, los mixtos por su parte relevante]. **Dieciséis** son de bloqueo, consulta o estado oculto:

| Con Rust | Commits |
|---|---|
| Lo impide (5) | `003cb2b`, `be5bef1`, `ad06b8e`, `3318e28`; `a13e051`, solo de pruebas |
| Más visible (7) | `b2c2437`, `d08bf80`, `c20d003`, `782fe61`, `03a4988`, `46cd134`, `63e9885` |
| Ni eso (4) | `56962f7`, `a31a4cc`, `20cc1e7`, `1830bae` |

Los tres primeros solo si alguien diseña antes el tipo `TorneoBloqueado`. De los otros 34, los tipos impiden dos (`2916888`, `d2ea498`) y parte de otros dos (`451980b`, `c9639af`). **Total: 7 de 50, más 2 a medias.**

Peor para mí: escribí un control estático de unas 20 líneas en Python, «quien revisa el estado del torneo tiene que bloquear en esa función». Sobre el código anterior a `003cb2b` señala 7 de las 8 funciones que ese commit arregló, y también el pesaje, que se corrigió 14 días después en `be5bef1`. Dio tres falsas alarmas y no ve `ad06b8e` [M-B].

## Ataque

**A.** Su mejor argumento es que tres arreglos chicos bastan, y el primero protege a la mesa. Lo medí con 0,5 CPU, la página pedida cada 2 s y una lectura chica cada 0,1 s (combate en el paso 1, llave en los otros) [M-B, dos a cuatro corridas de 120 lecturas]:

| Servidor | p95 de esa lectura | Máximo |
|---|---|---|
| Paso 1 de A (límite de 12, 58 llamadas) | 518–677 ms | 0,9–1,5 s |
| Python con resumen (paso 3) | 6–7 ms | 7 ms |
| Rust, mismas 58 llamadas | 15–17 ms | 67–72 ms |

A midió 0,24 s como máximo; aquí no se sostiene. El paso 1 solo no llega a su meta de 300 ms ni leyendo. El paso 3 es requisito para el torneo, y depende de Kike. Además, su plan no previene más errores de bloqueo, y hubo siete `fix:` de concurrencia.

**C.** Su mejor argumento es quitar el proceso único sin reescribir reglas. Pero Cloudflare dice que [un isolate atiende muchos pedidos a la vez](https://developers.cloudflare.com/workers/platform/limits/) y que los 128 MB son por isolate [L-B]: que las lecturas dejen de competir no está garantizado. Y lleva los bloqueos, que ya dieron siete errores, a un camino que nadie ejecutó. Confirmé su memoria: 86 MB al importar, 150 con argon2 y 105 con 19 MiB [M-B; C obtuvo 159]. Su remedio tiene un hueco: verificar un hash viejo usa los 64 MiB viejos aunque se configure menos [M-B]. Quien no entre antes podría pasar el límite.

## Respuestas

- **«Obliga a reescribir las reglas de medallas» (A y C).** Cierto, y los errores de medallas (`bd2249e`, `0e51ab7`, `bb36a09`) compilarían igual en Rust.
- **`_bump_version` (C).** También me afecta; por eso mi plan mueve `/live` antes de escribir.

## Concesiones

- Retiro mi razón principal, los bloqueos: buena parte se consigue con una prueba.
- Retiro «SQL visible»: el prototipo no comprueba sus consultas al compilar [L-B].
- Un id fuera de rango da `400` en el prototipo y no `422` [M-B].
- De A tomo la prueba que fija consultas por ruta; de C, bajar la memoria de argon2.

## Postura final

No migraría a Rust ahora: haría el plan de A con el resumen adelantado y el control estático de bloqueos en el CI. Rust queda como salida preparada, empezando por lecturas, si el ensayo falla por CPU de Python y no por viajes a la base. De mi plan haría ya solo el oráculo HTTP sobre Postgres, que sirve a las tres.

## La prueba que decide

En `dev`, con Render Starter y el torneo sembrado, una hora con la página pedida cada 2 s mientras se cargan rounds, con las 58 llamadas y con el resumen. Si con el resumen el p95 del round queda bajo 300 ms, sin `500` y con menos de media CPU, gana A. Si falla por CPU, se prueba Rust; si falla por Render, el mismo guion va a Workers.
