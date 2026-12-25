# Acta de la vuelta 1

Escribe quien coordina el debate, después de leer las tres posturas y las tres réplicas. Las citas están en esos archivos.

## Las tres posturas

- **A, seguir en Python sobre Render:** Starter, límite de 12 pedidos a la vez, juntar consultas, un resumen por torneo.
- **B, migrar a Rust por partes:** Rust delante en el mismo contenedor, Python como oráculo. Su razón principal no fue la velocidad: que olvidar un bloqueo no compile.
- **C, FastAPI en Python Workers:** sin reescribir reglas, con un Durable Object para la pantalla en vivo. Su razón: que no duerma ni tenga un proceso único.

## Los ataques que cambiaron algo

| Quién a quién | Ataque | Qué pasó |
|---|---|---|
| C a todos | El vigilante de correos consulta cada 60 s y no deja dormir a Neon: con un servidor siempre encendido, las 100 CU-hora gratis se acaban hacia el día 17 | Aceptado por los tres. El «paso 0» de A dejó de ser gratis |
| B y C a A | El límite de 12 evita el atasco, pero la mesa hace la misma cola que el público: una lectura chica tuvo p95 de 466 a 756 ms (C) y de 518 a 677 (B), no los 240 ms que decía A | La cifra de A se cayó |
| B a sí misma | Leyó los 50 commits `fix:` desde octubre: Rust habría impedido 7, y 2 a medias | Retiró su razón principal |
| A y B a B | Una guardia de unas 30 líneas en Python ve los bloqueos olvidados: 3 de 3 quitados a propósito (A); 7 de las 8 funciones de `003cb2b` (B) | Aceptado por B |
| A y B a C | Python en Workers no se pudo correr aquí; 128 MB de tope contra 116 a 159 MB medidos en nativo | C pasó de «mudar» a «ensayar aparte» |
| C a sí misma | Que el público deje de estorbar a la mesa en Workers es un supuesto | Lo retiró como ventaja |

## Cómo terminó cada una

- **A:** primero que el vigilante duerma; después Starter, límite, guardia de bloqueos, consultas y resumen. Rust, como segunda etapa si la guardia deja pasar errores reales.
- **B:** no migrar ahora. El plan de A con el resumen adelantado; Rust, como salida preparada si el ensayo falla por CPU de Python.
- **C:** hoy no conviene mudarse. El plan de A más un cupo para la mesa; Workers, como ensayo aislado.

Las tres propusieron la misma prueba: una hora en `dev` con Render Starter y el torneo sembrado, la página pedida cada 2 s mientras se cargan rounds, con el p95 del round bajo 300 ms.

## Por qué cambiaron

Porque midieron la razón propia en lugar de la ajena. A perdió su cifra, B su razón y C su ventaja. Ninguna perdió por esfuerzo ni por plazo.

## Lo que quedó flojo

- Convergieron muy rápido. Las tres compararon contra el Python de hoy arreglado, no contra lo mejor que cada camino puede llegar a ser.
- Nadie midió una **escritura** mientras el público mira. Lo hizo quien coordina antes de la vuelta 2: `hechos.md`, sección 8.
- «Hay tiempo y recursos de sobra» casi no apareció: discutieron el próximo torneo, no los próximos dos años.
- C defendió la mudanza entera. Nadie defendió usar Cloudflare solo para una parte.
