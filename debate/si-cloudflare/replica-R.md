# Réplica R: el objeto se queda, Rust no

**[M]** medido en `/tmp/r-4r`, local; **[L]** leído; **[S]** supuesto.

## 1. ¿La ventaja era de Rust o del objeto?

**Del objeto.** Porté mi rebanada a TypeScript dentro del mismo objeto, con las mismas consultas y las reglas de T [M]:

| | TypeScript | Rust |
|---|---|---|
| 195 lecturas; 367 y 338 pedidos de juego | 0 distintos, tablas iguales | referencia |
| Guardar, p50 en `workerd` (2 corridas) | 1,3 y 1,4 ms | 1,4 y 1,4 ms |
| CPU al guardar | 0,85 ms | 1,4 y 1,6 ms |
| Líneas | 334 | 484, más 319 de reglas |

Mi Rust incluye además D1 y más reglas. El juez fue mi Rust, no Python. Dos celulares a la vez: 40 de 40 bien.

**Lo que queda para Rust.** Puse a propósito un cierre `async` en la transacción. TypeScript lo compila; en un objeto mínimo, al fallar a mitad, las dos filas quedaron guardadas [M]. Rust no lo compila [M]. Pero dos líneas de tipos hacen que TypeScript también lo rechace [M].

## 2. Ataques

**A T, lenguaje.** Que Kike arregle el backend es supuesto. Su compilador dejó pasar dos `await` olvidados con `pg`. En el objeto las consultas son síncronas: ese olvido no existe. **TypeScript es más seguro con mi base que con la suya.**

**A T, base.** Con las mismas reglas, guardar en `wrangler dev` tarda 4,4 ms en el objeto (una corrida mía [M]) contra 27 y 31 suyos con Neon a 2,4 ms. Nadie nota 20 ms [S]. Lo serio es otro: T admite que `/live` y los correos piden un objeto o un cron. Tendría estado en dos lugares y el bloqueo pasando por un Hyperdrive cuya documentación no nombra `FOR UPDATE` [L].

**A P, lenguaje.** P no pudo correr Pyodide. Yo sí, con el paquete de npm, en Node: su `app/` sobre SQLite, con argon2 simulado. Mismos bytes que en nativo [M].

| p50 | Nativo | Pyodide | Veces |
|---|---|---|---|
| Categorías con inscritos | 5,3 ms | 20 ms | **3,7** |
| Guardar un round | 4,4 ms | 6,3 ms | 1,4 |

- Su límite era tres veces la CPU: una ruta de cuatro lo pasa.
- **Memoria:** 75 MB tras importar. Al reservar los 64 que pide argon2, **128 MB: justo el tope**, sin contar JavaScript ni `cryptography`.
- A su favor: funciona y toca poco código.

**A P, base.** P mismo no movería la base en Cloudflare, y su aviso en vivo suma un proveedor.

## 3. Lo que dicen contra lo mío

- **Convivir:** T migra ruta por ruta sobre la misma base; yo no puedo. Es su mejor argumento. Mi corte es de una vez, con la vuelta a Postgres ensayada: 4.934 filas, cero distintas [M].
- **Herramientas:** pierdo Alembic, los `ENUM` y los informes de Postgres.
- **Un hilo para todo:** con un resumen por página alcanza; con 61 llamadas queda al límite.

## 4. Concesiones

1. **Retiro Rust.** Mi condición era que TypeScript pasara la misma prueba con menos código. Pasó.
2. La latencia sola no justifica cambiar de base.
3. Mis 1,4 ms no incluyen red ni réplica de Cloudflare.

## 5. Postura final

- **Lenguaje: TypeScript.** Rust solo si Pacha va a tocar el código a mano y lo prefiere por venir de C++.
- **Base: un Durable Object con SQLite**, jurisdicción `us`, copia diaria afuera y la transacción envuelta en esos tipos. Si el cambio debe ser gradual, Neon.
- **Supabase, mudándonos: no.** No mejora a Neon.
- **Supabase, quedándonos en Render: no por ahora.** Primero, arreglar `watch`. Gratis no guarda copias; Pro vale 25 USD solo por el panel y la copia diaria.

## 6. La prueba más barata

- **Lenguaje:** portar «deshacer» y «corregir» a TypeScript, meter los mismos ocho errores en los dos y contar cuáles ve cada compilador. Si Rust ve dos más, vuelvo a Rust.
- **Base:** desplegar esta rebanada con datos inventados y guardar 200 rounds desde Vercel. Si el p95 pasa de 100 ms, Neon.
- **Supabase:** arreglar `watch` y mirar una semana las CU-hora de Neon. Si van a pasar de 100 al mes, comparar Neon Launch con Supabase Pro.
