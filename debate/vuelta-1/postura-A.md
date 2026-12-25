# Postura A: seguir en Python sobre Render y optimizar midiendo

**[M]** medido en `hechos.md` · **[M-A]** medido por mí en la copia local · **[C]** leído en el código · **[L]** leído en documentación · **[S]** supuesto.

## Tesis

En un torneo se notarían tres problemas: el servidor duerme, se atasca con muchos pedidos juntos y consulta de más. Los tres se corrigen en este código, de a uno y con vuelta atrás.
Rust o Workers también podrían evitarlos, pero cambiando a la vez algo que hoy funciona. Rust, además, obliga a reescribir las reglas que deciden medallas.

## Plan, en orden

**0. Publicar `dev` y pagar Render Starter (7 USD al mes [L]) antes del torneo.** Con 0,1 CPU la página del torneo tarda 8,7 s aun sin atascarse; con 0,5 CPU, 1,0 s [M]. No es código.

**1. Quitar el atasco.** Un middleware ASGI en `app/main.py` admite 12 pedidos a la vez, sin contar `/live`. Las 58 llaves juntas pasan de atascarse a responder en 0,7 s [M]. Con 0,5 CPU, leer un combate
durante 14 ráfagas esperó como mucho 0,24 s [M-A]; medí una lectura, no la carga de un round. `estancamiento.py` pasa a ser una prueba del CI con Postgres.

**2. Quitar las consultas por fila [C].**

- `_select_registrations` (`services/registrations.py`) no carga atleta ni club. Cargarlos juntos baja la CPU de 175 a 33 ms [M].
- `read_queue` (`services/queue.py`) y `_fill_athlete_details` (`services/live_board.py`) consultan por combate y por categoría. Probé juntarlas: la foto en vivo baja de 92 a 13 consultas y de 42 a 14 ms de CPU;
  las cuatro colas, de 95–100 a 10. El JSON salió idéntico en las cinco respuestas [M-A].
- `bracket_of_category_or_404` (`services/brackets.py`) no carga los rounds: una llave de 16 cuesta 21 consultas [M].

Una prueba fija el máximo de consultas por ruta, para que no vuelvan.

**3. Un resumen por torneo.** Un endpoint nuevo reemplaza los 58 pedidos de `fetchCategoryStats`: 1,5 ms de CPU contra unos 400 [M]. No quita nada; Kike cambia una llamada cuando
quiera. Incluir los inscritos por categoría evita también los 127 pedidos del pesaje.

**4. Medir donde importa.** Registrar por pedido ruta, duración y cantidad de consultas, sin datos personales. Después, un ensayo en `dev` con Starter y el torneo sembrado, porque todo lo anterior es local.

**5. SQL a mano, solo si una ruta no cumple.** Baja la CPU entre 3 y 22 veces frente a hoy [M], pero repite en texto lo que ya dicen los modelos.

**Cuándo se deja.** Cuando el ensayo cumpla cuatro metas que propongo yo: página del torneo bajo 1 s, round guardado bajo 300 ms en el p95 durante una ráfaga, menos de la mitad de la CPU ocupada
y consultas que no crezcan con las filas. Después se vuelve a las reglas dudosas de `BACKLOG.md`.

## Qué gana cada persona

- **Mesa de control:** cargar un round deja de depender de cuánta gente mira.
- **Público:** la página abre en cerca de un segundo y completa. Hoy, si una llave falla, `fetchCategoryStats` la omite en silencio [C].
- **Abel:** listas de inscripciones y pesaje más rápidas, sin una migración antes de su evento.
- **Kike:** el mismo contrato y una llamada en lugar de 58.
- **Pacha:** cambios chicos con prueba, y tiempo para las reglas.

## Riesgos

- El límite acota el atasco, no elimina su causa: la sesión sigue reteniendo la conexión. Si alguien sube el 12 sin entenderlo, vuelve.
- El atasco es intermitente: en mis cuatro ráfagas contra `dev` ya usado no apareció [M-A], aunque en `hechos.md` sí. La prueba debe repetirse, y recién arrancado.
- Cargar distinto puede cambiar el orden de los combates, que hoy no está fijado. Hay que fijarlo antes y comparar el JSON.

## Qué no resuelve

- Con el mismo SQL, Python gasta 6 a 8 veces más CPU que Rust [M].
- Sigue habiendo un solo proceso: si cae, se corta para todos. Dos exigen sacar de la memoria la versión de `/live` [C].
- No arregla la mala señal, el trabajo sin internet ni las reglas de medallas en duda.
- Neon gratis sigue durmiendo; con gente mirando no debería [S].

## Qué me haría abandonarla

1. Que tras los pasos 1 a 3 el ensayo no cumpla las metas y el tiempo se vaya en CPU de Python, no en viajes a la base. Eso favorece a Rust.
2. Que haya varios torneos grandes a la vez y no alcance 1 CPU de 25 USD.
3. Que Render falle en el ensayo de una forma que otra plataforma, medida igual, no repita.
4. Que otra postura muestre, funcionando y con el simulador completo en verde, una mejora que la mesa o el público noten y este plan no dé.
