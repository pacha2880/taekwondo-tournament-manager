# Réplica A: Python en Render, optimizar por pasos

**[M-A]** medido por mí en local · **[M]** medido en `hechos.md` · **[C]** código · **[L]** documentación · **[S]** supuesto.

## 1. Ataques

**A B, en los bloqueos, su mejor argumento.** Dice que abandonaría si una prueba en Python los vigilara igual de bien. Armé una fuera del repo: 32 líneas que escuchan la sesión de SQLAlchemy y
anotan cada escritura de combates, rounds, inscripciones o llaves sin el torneo bloqueado [M-A].

- Con la suite entera (475 pasan) vio 5.274 escrituras con bloqueo. Sin él, solo crear un torneo y preparativos de las pruebas.
- Quité a propósito un bloqueo en pesaje, otro en rounds y otro en la cola. Las pruebas de esos archivos siguieron en verde en SQLite; la guardia marcó los tres.

No iguala al compilador: solo ve lo que las pruebas ejecutan y no detecta un estado revisado antes de bloquear. Pero puede estar en el CI antes de tocar nada, y B recién protege las escrituras en su paso 6 de 7.

**A C, en «una plataforma que no duerma ni tenga un proceso único».** El sueño lo quita Starter, como C admite. Lo otro cambia un proceso conocido por isolates de 128 MB. El servidor de hoy ocupa 94 MB al arrancar y
**116 MB** tras pedir una vez cada una de 18 rutas, en fila y sin iniciar sesión [M-A, nativo, con uvicorn]. Pasarse no tumba todo:
Cloudflare termina los pedidos en curso y abre otro isolate, aunque bajo carga extrema puede cancelar algunos [L]. En WebAssembly el consumo puede ser otro [S].

## 2. Respuestas

- **«Rust sirve las 58 llaves sin que Kike cambie nada» (B).** Cierto. Con 0,1 CPU, Rust tardó 0,13 a 0,22 s y Python con límite, 6,3 a 7,5 s; con 0,5 CPU, Python tardó 1,1 a 1,2 s [M-A].
  Mi resumen por torneo gasta 1,5 ms de CPU [M], contra unos 13 ms de Rust con 58 pedidos [M-A], pero necesita a Kike.
- **«El vigilante mantiene despierto a Neon» (C).** Tiene razón, y golpea mi paso 0. `watch` consulta cada 60 s [C]. Con Starter serían 182 CU-hora al mes contra 100 gratis [cálculo de C].
  Al agotarse, Neon **suspende la base hasta el período siguiente o hasta pagar** [L]: a 0,25 CU, hacia el día 17.

## 3. Concesiones

- Retiro que el paso 0 «no es código». Antes de Starter, el vigilante debe dormir hasta el próximo cierre o reintento de correo, y despertarse si cambia un plazo.
- B me convenció de que los bloqueos pesan más que la velocidad: los dos arreglos de «Unreleased» en el `CHANGELOG` son de concurrencia [C]. La guardia entra al plan.
- Omití `start`, que según `BACKLOG.md` tarda unos segundos en Neon con 300 inscritos. Entra en el paso 2.
- Un solo proceso sigue siendo un punto único de falla.

## 4. Postura final

Seguir en Python sobre Render, en este orden: vigilante que deje dormir a Neon, Starter, límite de pedidos, guardia de bloqueos, consultas por fila y resumen por torneo.
Rust queda como segunda etapa, justificada por seguridad de las escrituras y no por velocidad, si la guardia deja pasar errores reales. Workers no entra mientras nadie muestre la app completa corriendo dentro de sus límites.

## 5. La prueba que decide

Una hora con el torneo sembrado y Neon real: las páginas en curso y de pesaje cada 2 s, mientras una mesa carga rounds y alguien inicia sesión. Corre A en Starter con sus pasos hechos, y la misma app
en un Worker contra otra rama de Neon.

- **Gana A** sin ningún `5xx`, con el round guardado bajo 300 ms en el p95 y la mitad de la CPU libre; las metas son mías.
- **Gana C** si A falla y el Worker cumple las mismas metas sin superar 128 MB.
- **Gana B** si A falla por CPU de Python, o si al reintroducir los errores de concurrencia ya corregidos la guardia y el caos dejan pasar alguno que los tipos de Rust habrían impedido.
