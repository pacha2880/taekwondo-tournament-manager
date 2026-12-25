# Réplica B, vuelta 3: Rust no es la respuesta, y a A le falta una pieza

Pruebas en `/tmp/b-3r/`: 0,5 CPU, base a 2,4 ms, cuatro mesas guardando una vez por segundo, copia y mezcla pública de A.

## Contra A

Su número aguanta: 98 ms con 40 páginas por segundo **[M, una corrida]**. Pero mide solo el `POST`. Después, `addRound` llama a `refresh()` y la página pide categoría, llave, inscripciones, torneo y podios **[C]**.

**1. Un solo administrador rompe su puesto 1.** A deja ese hueco para el ensayo. Ya se ve **[M, `cada10.py`]**: 20 páginas públicas por segundo y una persona que abre el panel cada 10 s.

| Panel | p95 al guardar | p95 hasta ver el round | Mediana del panel |
|---|---|---|---|
| De hoy, 58 llaves con token | **878 y 910 ms** | 1.384 y 1.297 | 1,8 s |
| Con el resumen de A | 155 y 163 ms | 321 y 249 | 0,5 s |

El ritmo es exagerado **[S]**, pero cada apertura frena lo que se guarda en esos 1,8 s. El resumen va junto con la copia, y aun así pasa apenas los 150 ms con que A reabriría.

**2. La copia da un podio viejo a quien termina la final.** El admin lee los podios sin token (`getCategoryPodium`) **[C]**, y pasan por la copia. Con un visitante leyéndolos cada 2 s, en 12 de 12 finales la mesa recibió el podio sin oro. Sin copia, 0 de 12 **[M, `acta.py`]**. Esa página no se refresca sola, y el acta para imprimir usa la misma lectura **[C]**. Bastaría dejar `/podiums` fuera de la copia **[S]**.

## Contra C

Intenté romper el objeto y no pude **[M, `grande.py`, `workerd`, una corrida]**. Con el torneo al doble, ocho mesas y 500 pantallas, p95 de 30 ms al guardar; 129 si además abren paneles. Las 58 llaves que ahogan a Python salen en 104 ms, sin público. Es su mejor argumento, y no lo usó.

Falla el alcance:

- **Los 5 ms no son lo que ve la mesa.** Inscripciones, categoría y podios no están en su objeto **[C]**. En Python, sin público, guardar tarda 58 ms y ver el round, 102 **[M]**: casi todos esos 44 ms de lecturas quedan **[cuenta]**, más la red sin medir.
- El panel también pide inscripciones, que siguen en Postgres: hacen falta los arreglos de A, más otra plataforma.
- Lo suyo propio es el reinicio, y C admite que no hay evidencia de que haya dolido.

## Lo que dicen contra mí

- **A: después, optimizar no lo nota nadie.** Con el panel no es cierto, pero el remedio no es Rust. Con 40 páginas por segundo y una mesa abriendo el panel tras cada combate, serví sus 58 llaves desde Rust en el mismo medio núcleo: el panel tardó 544 y 499 ms. Con el resumen en Python, 394 y 412 **[M]**. **Cambiar la pregunta rindió más que cambiar el lenguaje.**
- **C: la suite no sirve fuera de Python.** Me sirvió, 506 de 507, pero dejó pasar 2 de 6 errores puestos a propósito.

## Concesiones

- **¿Queda un problema real que nombre a Rust? No.** El panel nombra una consulta; la señal, el formulario de Kike; las reglas en duda, a Abel; el reinicio, si doliera, a C.
- Congelar funciones es un costo seguro por un beneficio que no puedo mostrar.
- Perder el OpenAPI que sale del código es un retroceso.

## Postura final

**Retiro la reescritura.** Python en Render y el plan de A, con dos correcciones: copia y resumen juntos, y ningún podio viejo. De mi trabajo queda la comparación directa de respuestas. Rust se reabre solo si, con resumen y SQL a mano, la CPU sigue llena en un torneo real.

## La prueba más barata

Una tarde con `dev` en Render Starter, copia y resumen: cuatro celulares, público simulado y alguien abriendo el panel cada minuto. Se cronometra **desde el toque hasta ver el round** y se reinicia el servidor en medio.

- p95 al guardar de 150 ms o menos y reinicio tolerable: A, y se para.
- El reinicio detiene la mesa: C.
- CPU llena sin consultas de sobra: Rust.
