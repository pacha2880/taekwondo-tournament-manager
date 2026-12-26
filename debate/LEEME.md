# El futuro del backend: por dónde empezar

Rama `debate/futuro-backend`, salida de `dev` en `43243b9`. **Es para leer y atacar, no para mergear.**

**La pregunta de Pacha:** optimizar de a poco, migrar a Rust o pasar de Render a Cloudflare Workers; y si se pasa, con qué lenguaje y qué base, Supabase incluida.
**La respuesta propuesta:** quedarse en Python sobre Render, hacer ocho cambios chicos y parar. Si se pasa: TypeScript, y la base se queda en Neon. Supabase, por ahora no.

## Qué leer

1. **`recomendacion.md`** (5 minutos): qué hacer, por qué no lo otro y qué evidencia lo cambiaría.
2. **`hechos.md`**: los números, cada uno marcado como medido, leído, visto en el código o supuesto. Las secciones 4, 8, 9, 10, 11, 14 y 15 sostienen la recomendación.
3. **Las actas**, en orden: `vuelta-1/acta.md`, `vuelta-2/acta.md`, `vuelta-3/acta.md` y `si-cloudflare/acta.md`. Cada una dice qué defendía cada postura, qué ataque la movió y qué quedó flojo.
4. Si hace falta el detalle: las posturas y réplicas de cada carpeta, `plataformas.md` (precios y límites, con enlaces) y `reglas.md`.

Para repetir un número: `medidas/` tiene los guiones generales y `prototipos/LEEME.md` dice qué hay en cada prototipo y dónde espera estar.

## Qué quedó sin comprobar

- **Nada se midió desplegado.** Render, Neon, Vercel y Cloudflare son supuestos: la distancia a la base (se usó 2,4 ms), la CPU real de Starter y cuántos pedidos llegan de verdad.
- **Cuánto absorbe la caché de Vercel.** Y cuánta gente mira a la vez, y si mira la misma llave. De eso depende si a Python le llega una página cada 2 s o cien por segundo, y si hace falta la copia corta.
- **Un torneo real.** El de prueba tiene 300 inscritos y 58 llaves inventados. Nadie sabe cada cuánto se abre el panel, ni si la señal o un reinicio frenaron alguna vez a la mesa.
- **El frontend no se corrió.** Sus pedidos se imitaron leyendo el código de Kike.
- **`FOR UPDATE` a través del Hyperdrive real,** y Python dentro de `workerd`.
- El arreglo del atasco (PR #59) entró a `dev` después; se midió con un tope equivalente.

## Dónde atacar

1. **¿Está bien puesta la carga?** Si una mesa real carga un round cada uno o dos minutos, la carga suave guarda 10 a 20 veces más seguido y la dura, 60 a 120. Si con carga real hoy ya alcanza, sobran los cambios 1 a 3.
2. **¿Convergió demasiado?** Las tres vueltas terminaron en Python. Las posturas, los hechos y las actas salieron del mismo modelo, coordinado por una sola sesión. Defiende Rust o el Durable Object mejor de lo que se hizo aquí.
3. **La copia corta** (cambio 8) es la pieza con más riesgo: puede mostrar algo viejo. ¿Qué otra lectura sin token usa la mesa? ¿Qué pasa en un despliegue, cuando Render solapa dos procesos?
4. **Los «7 de 50»** errores que Rust habría evitado son la clasificación de un agente. Repítela.
5. **Lo que no se puede repetir desde la rama:** las secciones 12 y 15 y los «50, 22 y 16 ms» de la 14 y las del panel servido por Rust tienen los guiones, pero no sus salidas crudas.
6. **La prueba barata que falta:** contar una semana de pedidos por ruta en Render. Vale más que otra vuelta de debate.

## Cómo se revisó

Dos revisores sin contexto, uno después del otro. El primero encontró que la tabla de portada llevaba un cambio que el texto no decía, que faltaba publicar `dev` antes, que el vigilante «cada hora» fallaba con Render gratis y que un
argumento contra Rust ya estaba refutado. El segundo confirmó los números y encontró que nadie había medido, con el plan puesto, a mucha gente mirando llaves distintas, y un bucle en el prototipo de la copia si la base fallaba. Se
midió, se arregló el prototipo y la copia volvió al plan como cambio 8, atada al público que se espere.
