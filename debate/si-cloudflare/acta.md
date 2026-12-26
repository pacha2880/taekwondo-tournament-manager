# Acta del cuarto debate: si pasamos a Cloudflare

Escribe quien coordina. La mudanza se da por hecha; si conviene, lo contesta `../recomendacion.md`.

## Las tres voces

- **T:** TypeScript, y seguir en Neon con Hyperdrive.
- **R:** Rust, y todos los datos en un Durable Object con SQLite.
- **P:** Python en Workers, y Supabase.

## Los ataques que cambiaron algo

| Quién a quién | Ataque | Qué pasó |
|---|---|---|
| R a sí misma | Llevó su rebanada a TypeScript dentro del mismo objeto: mismas respuestas, 1,3 y 1,4 ms contra 1,4 y 1,4, con menos código | **Retiró Rust.** La ventaja era del objeto, no del lenguaje |
| R y T a P, y P a sí misma | Corrieron su app en Pyodide: funciona, con los mismos bytes, pero la contraseña del equipo pasa los 128 MB y la CPU sube hasta 3,7 veces | Python queda sujeto a una prueba desplegada |
| T a P | El `worker.py` de P enciende el vigilante de correos en cada pedido | Aceptado como boceto; se arregla con una variable |
| T a R | Con un solo objeto no se puede migrar por partes, y un torneo frena a otro: con 60 páginas por segundo cae de golpe | R lo concede: «es su mejor argumento» |
| P a sí misma | En Cloudflare, Supabase hace lo mismo que Neon | **Retiró Supabase** en los dos escenarios, salvo que la app guarde archivos |

## Cómo terminó cada una

| | Lenguaje | Base | Supabase mudándonos | Supabase en Render |
|---|---|---|---|---|
| T | TypeScript | Neon | no | no |
| R | TypeScript | un Durable Object; Neon si el cambio es gradual | no | no por ahora |
| P | Python si pasa la prueba; si no, TypeScript | Neon | no | hoy no; Pro si la app guarda archivos |

## Lo que quedó flojo

- T agregó una advertencia que vale para cualquier camino: Neon gratis solo vuelve 6 horas atrás; con datos de menores hace falta una copia diaria aparte, o un plan pago.
- Nadie desplegó nada. `FOR UPDATE` por el Hyperdrive real es la duda más grande de T.
- P escribió su réplica en dos partes: la primera sesión se cortó después de medir y otra, sin contexto, retomó sus salidas. No repitió la suite en WebAssembly.
- T y R comparten reglas (las 53 líneas de TypeScript de la vuelta 2). Un error ahí engañaría a las dos.
- No se portaron sorteo, poomsae, ranking, correos ni Firebase a TypeScript.
