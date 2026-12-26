# Réplica P

**Me corrijo.** El Python de este repo sí corrió en WebAssembly: Pyodide 314, desde npm, en Node [M]. No en `workerd` ni en Cloudflare.

## 1. Ataques

- **TypeScript (T).** Lo fuerte: Kike podría arreglar el backend. Pero T admite que la ventaja son menos viajes, y Python con menos guarda en 22 ms (`hechos.md`) contra sus 27 y 31 [M]. Quedan 90 operaciones por portar, con las reglas en dos lenguajes mientras tanto.
- **Neon (T).** Acierta, con una deuda: su cron, si consulta cada minuto, agota el plan gratis el día 17.
- **Rust (R).** Lo fuerte: 195 lecturas idénticas y un estado olvidado no compila. Pero la rapidez la pone SQLite, según R, y los tipos de T marcaron el mismo olvido [M]. Queda un backend que Kike no lee.
- **El objeto (R).** Guardar en 1,4 ms impresiona, pero sin red ni réplica de Cloudflare. Se pierden `ENUM` y el `lower('Ñ')` que detecta nombres repetidos. Y hay que rehacer los bloqueos: en D1 sin versión, R perdió 5 ganadores de 7.

## 2. Lo que dicen contra lo mío

T cedería si Python pasara la suite con CPU y arranque aceptables [M]:

- **Suite en WebAssembly, con SQLite:** de 507 pruebas, 472 pasan, 32 se saltan por pedir Postgres y 3 fallan: una por falta de hilos y dos por mi arnés. Contraseñas y firma de Firebase, simuladas.
- **Contra Postgres:** cinco lecturas con el mismo JSON que en nativo. Dos celulares sobre el mismo round: 20 de 20, un `201` y un `409`.

| Base a 2,4 ms: p50 y CPU | Nativo, `psycopg` | Nativo, `pg8000` | WebAssembly, `pg8000` |
|---|---|---|---|
| Categorías | 35 ms, 9 | 69 ms, 15 | 77 ms, 26 y 28 |
| Llave más grande | 82 ms, 12 | 181 ms, 21 | 195 y 199 ms, 30 y 36 |
| Guardar | 64 ms | 131 ms | 130 a 144 ms |

- **La espera la duplica el controlador, no WebAssembly.** Cloudflare admite `psycopg` y recomienda `asyncpg` [L]; ahí no los probé.
- **CPU:** casi el doble con el mismo controlador, unas tres veces la de hoy. **Toca mi propio límite de abandono.**
- **Arranque:** importar tarda 3 s. Cloudflare parte de una foto de la memoria y publica 1,03 s de media [L].

**Mi hueco mayor es la memoria.** El tope es 128 MB [L].

| [M] | WebAssembly | Más JavaScript, en Node |
|---|---|---|
| Sirviendo | 75 MB | 110 MB |
| Doce pedidos, cuatro con todas las inscripciones | 108 MB | 144 MB |
| Reservando los 64 MiB de argon2 | **132 y 196 MB** | 167 y 232 MB |

La contraseña del equipo **no entra**: habría que verificarla en otro Worker, en Rust. La app sola entra con poco margen, y no sé cuánto cuenta `workerd`.

## 3. Concesiones

- La memoria baja en WebAssembly, pero no la de la contraseña. Ahí Rust es mejor.
- «Cuatro archivos» era optimista: faltaban contraseñas y, quizá, controlador.
- Python no cabe en Workers gratis: 26 ms de CPU contra 10.
- Mudándonos, Supabase no gana. Retiro esa mitad.

## 4. Postura final

**Lenguaje: Python, si pasa la prueba de abajo.** Conserva las reglas probadas. Si no pasa, TypeScript. Rust, solo para la contraseña.

**Base: Neon, sin moverla**, por Hyperdrive sin caché.

**¿Supabase?**

- **Mudándonos: no.** Hace lo mismo que Neon.
- **Quedándonos en Render: hoy tampoco.** Arreglar `watch` no cuesta plata. Neon Launch siempre despierto ronda 19 USD y vuelve a cualquier punto de 7 días; Supabase Pro cuesta 25 y copia una vez al día [L].
- **El caso para elegirlo:** la app empieza a guardar archivos, como fotos o certificados, y Pacha quiere base, archivos y copias en una sola cuenta de precio casi fijo. Entonces Pro, con la API automática apagada. El gratis, nunca con datos reales: no tiene copias.

## 5. La prueba más barata

- **Lenguaje, un día [S]:** desplegar este `app/` con `psycopg` y datos inventados. Python sigue si 1.000 lecturas y 12 pedidos juntos no dan errores de memoria, categorías gasta menos de 30 ms de CPU y el arranque baja de 2 s.
- **Base, una hora [S]:** dos celulares sobre el mismo round, 60 veces, por el Hyperdrive real contra una rama de Neon. Un solo doble `201` la descarta.
- **Supabase, sin código nuevo:** tras arreglar `watch`, mirar un mes las CU-hora de Neon y preguntar a Abel si necesita subir archivos.
