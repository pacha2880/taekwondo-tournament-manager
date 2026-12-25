# Réplica C: Cloudflare Workers

**[M]** medido por mí en la copia local · **[L]** leído · **[C]** cálculo propio · **[S]** supuesto.

## 1. Ataques

**A: su mejor argumento es que el límite de 12 protege a la mesa.** Dice que leer un combate esperó como mucho 0,24 s. Repetí esa lectura con el límite y 0,5 CPU, rehaciendo la página pública completa cada 2 s durante 20 s [M]:

| Páginas a la vez | p95 | máximo |
|---|---|---|
| ninguna (2 corridas) | 11–14 ms | 31 ms |
| torneo en curso (5) | 466–756 ms | 977 ms |
| en curso y pesaje (3) | 704–813 ms | 1.620 ms |

El límite evita el atasco, pero la mesa hace la misma cola que el público. La meta de A es guardar un round en menos de 300 ms (p95); aquí no la cumple ni una lectura. Lo resolvería el resumen, que espera a Kike, o un cupo para la mesa, que A no propone.

**B: su mejor argumento es que olvidar un bloqueo no compile.** Con 29 líneas de Python que analizan el código vi que 41 de los 50 endpoints de escritura llegan a un bloqueo; los otros 9 son login, clubes, cuentas, usuarios del equipo y crear torneo [M]. `tests/test_repo_rules.py` ya vigila otras reglas así [L]. No comprueba que sea el bloqueo correcto ni su orden; Rust exigiría más. Pero eso no justifica reescribir 7.550 líneas: las dudas graves de `BACKLOG.md` son reglas de medallas, ranking y reclamos, que ningún compilador ve.

## 2. Respuestas

**Neon.** `watch` consulta la base cada 60 s, aun sin Brevo [M]. Neon se suspende tras 5 minutos [sin consultas activas](https://neon.com/docs/introduction/compute-lifecycle) [L]: con un servidor siempre encendido, no duerme.

- **Cuenta:** a 0,25 CU son 6 CU-hora diarias; las 100 gratis duran unos 17 días, menos si el cómputo escala [C].
- **Al agotarse:** Neon suspende el cómputo hasta el próximo período o hasta pagar. Las conexiones fallan con `53000`; no se borran datos ([planes](https://neon.com/docs/introduction/plans)) [L]. La API quedaría sin base.
- **¿Tope compartido?** Es por proyecto y cuentan todos sus cómputos [L]. El README llama a la base de `dev` «rama `dev` de Neon» [L]; si está en el mismo proyecto que producción, caen juntas. No vi el panel [S].
- **A quién perjudica:** hoy `watch` duerme con el Render gratis. El problema aparece al pagar Starter y afecta a A, a B y a mi convivencia con Render.
- **No es razón para mudarse.** A y B lo arreglan durmiendo `watch` hasta el próximo cierre, o pagando Launch, unos 19 USD al mes [C].

**B: `sqlx` no compila en Workers y `/live` pide un Durable Object.** Lo primero no me toca: conservo Python. Lo segundo es cierto: una pieza y un lenguaje más.

**A: Workers cambia algo que funciona.** Cierto, y aquí nadie pudo correr Python en Workers.

## 3. Concesiones

- Retiro como ventajas mías el fin de la espera de 23 a 38 s, que Starter quita por 7 USD, y el costo de Neon.
- Que en Workers el público deje de estorbar a la mesa sigue siendo [S]; el resumen de A ataca la causa con menos riesgo.
- De B acepto que la concurrencia es un riesgo real: los dos arreglos de «Fixed» sin publicar son de ese tipo [L].

## 4. Postura final

Hoy no conviene mudarse: primero va el plan de A, más un vigilante que deje dormir a Neon y un cupo para la mesa. Python en Workers queda como ensayo aislado, contra una rama de Neon y sin tráfico real. Solo pediría mudar producción si gana en algo que la mesa note y que Render, ya corregido, no pueda dar.

## 5. La prueba que decide

El torneo sembrado en Render Starter con los pasos 1 a 3 de A, en un Python Worker y en el piloto de B. Durante 30 minutos se cargan rounds mientras las páginas de curso y pesaje se rehacen cada 2 s.

- **Si A guarda con p95 bajo 300 ms y sin errores,** nadie se muda. Si falla, sigue quien cumpla con `tests/chaos` en verde.
- **Para B:** quitar los bloqueos de Python uno por uno. Si la prueba estática y el caos dejan pasar alguno que Rust habría impedido, su argumento vale.
