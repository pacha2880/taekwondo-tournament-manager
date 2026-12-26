# El futuro del backend: por dónde empezar

Rama `debate/futuro-backend`, salida de `dev` en `43243b9`. **Es para leer y atacar, no para mergear.**

**La pregunta de Pacha:** optimizar de a poco, migrar a Rust o pasar de Render a Cloudflare Workers; y si se pasa, con qué lenguaje y qué base, Supabase incluida.
**La respuesta propuesta:** quedarse en Python sobre Render, hacer siete cambios chicos y parar.

## Qué leer

1. **`recomendacion.md`** (5 minutos): qué hacer, por qué no lo otro y qué evidencia lo cambiaría.
2. **`hechos.md`**: los números, cada uno marcado como medido, leído, visto en el código o supuesto. Las secciones 4, 8, 11, 14 y 15 sostienen la recomendación.
3. **Las actas**, en orden: `vuelta-1/acta.md`, `vuelta-2/acta.md`, `vuelta-3/acta.md` y `si-cloudflare/acta.md`. Cada una dice qué defendía cada postura, qué ataque la movió y qué quedó flojo.
4. Si hace falta el detalle: las posturas y réplicas de cada carpeta, `plataformas.md` (precios y límites, con enlaces) y `reglas.md`.

Para repetir un número: `medidas/` tiene los guiones generales y `prototipos/LEEME.md` dice qué hay en cada prototipo y dónde espera estar.

## Qué quedó sin comprobar

- **Nada se midió desplegado.** Render, Neon, Vercel y Cloudflare son supuestos: la distancia a la base (se usó 2,4 ms), la CPU real de Starter y cuántos pedidos llegan de verdad.
- **Cuánto absorbe la caché de Vercel.** De eso depende si a Python le llega una página cada 2 s o cien por segundo.
- **Un torneo real.** El de prueba tiene 300 inscritos y 58 llaves inventados. Nadie sabe cada cuánto se abre el panel, ni si la señal o un reinicio frenaron alguna vez a la mesa.
- **El frontend no se corrió.** Sus pedidos se imitaron leyendo el código de Kike.
- **`FOR UPDATE` a través del Hyperdrive real,** y Python dentro de `workerd`.
- El arreglo del atasco (PR #59) entró a `dev` después; se midió con un tope equivalente.

## Dónde atacar

1. **¿Está bien puesta la carga?** Las mesas simuladas guardan entre 10 y 60 veces más seguido que una real. Si con carga real hoy ya alcanza, sobran los cambios 1 a 4.
2. **¿Convergió demasiado?** Las tres vueltas terminaron en Python. Las posturas, los hechos y las actas salieron del mismo modelo, coordinado por una sola sesión. Defiende Rust o el Durable Object mejor de lo que se hizo aquí.
3. **La copia corta** es la pieza con más riesgo: puede mostrar algo viejo. ¿Qué otra lectura sin token usa la mesa? ¿Qué pasa en un despliegue, cuando Render solapa dos procesos?
4. **Los «7 de 50»** errores que Rust habría evitado son la clasificación de un agente. Repítela.
5. **La prueba barata que falta:** contar una semana de pedidos por ruta en Render. Vale más que otra vuelta de debate.
