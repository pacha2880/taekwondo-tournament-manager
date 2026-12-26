# Riesgos y lo que nadie probó

## Pruebas que faltan

Todas se hacen contra lo desplegado, con datos inventados. `R1` a `R9`, en el piloto. Los umbrales son propuestas.

| | Duda | Prueba | Pasa con | Si falla |
|---|---|---|---|---|
| `R1` | ¿`SELECT … FOR UPDATE` bloquea de verdad por Hyperdrive? Su documentación no lo nombra; agrupa por transacción, así que debería **[S]** | las 23 pruebas de carreras, y el mismo round desde dos clientes, 200 veces | siempre un `201` y un `409`; ganadores en su lugar | se para. O quedarse en Python, o repensar con un Durable Object por torneo, que ata a Cloudflare |
| `R2` | ¿Un Worker cortado suelta el bloqueo? La documentación no lo dice | bloquear el torneo desde `psql`, mandar un round, cortar al cliente, soltar; y otra vez cortando con el bloqueo ya tomado | el siguiente guarda, o recibe 503 y guarda al reintentar, antes de 15 s; nada a medias; en `pg_stat_activity` no queda nadie `idle in transaction` tras 12 s | si el límite del rol no llega por Hyperdrive, fijarlo con `SET LOCAL` al abrir cada transacción y repetir. Si sigue, se para |
| `R3` | ¿Cuánto tarda con la red real? | guardar 200 rounds desde GitHub Actions; mirar el tiempo adentro del Worker y la cabecera `cf-placement` | p95 de 150 ms o menos, y `remote-` en la cabecera | menos viajes a la base; revisar la región |
| `R4` | ¿Aguanta la página de hoy? | 60 pedidos de categorías a la vez, veinte veces, mientras se guardan rounds | ningún error; el round, p95 de 500 ms o menos | bajar o subir el tope de Hyperdrive |
| `R5` | ¿Neon se duerme con Hyperdrive conectado? Una conexión quieta no debería despertarla **[S]** | nada durante 30 minutos y mirar su panel; dos veces | dormida las dos | Neon Launch, hasta unos 19 USD al mes por base, si Pacha lo acepta |
| `R6` | ¿Cuánta CPU y memoria usa? | métricas del Worker tras `R1` a `R4` | CPU p99 de 50 ms o menos; ningún reinicio por memoria | perfilar antes de seguir |
| `R7` | ¿Cuánto tarda el primer pedido tras una hora quieto? | uno, cinco veces | 2 s o menos, con Neon despertando | aceptarlo o pagar Launch |
| `R8` | ¿Entran las contraseñas? | una ruta de prueba que existe solo en el piloto: diez verificaciones seguidas y cuatro a la vez, con hashes de 19 y de 64 MiB | todos responden, CPU de 400 ms o menos | `scrypt` nativo, o rehacer las claves del equipo |
| `R9` | ¿Se vuelve atrás rápido? | publicar una versión rota y deshacer | menos de un minuto | avisar que un error se ve ese tiempo; prender grupos solo con alguien mirando |
| `R10` | ¿Aguanta `/live` a 300 pantallas en varios isolates? | 300 flujos abiertos diez minutos con un round por segundo (etapa 3) | todas reciben el cambio, p95 de 2 s o menos | el flujo se queda para el final o pasa a un Durable Object |
| `R11` | ¿Sale el correo en un minuto sin despertar a Neon? | un torneo de prueba que cierra a una hora fija (etapa 6) | un correo, uno solo, en 60 s o poco más; Neon duerme el resto del día | sumar el atraso de KV a lo prometido, o una alarma de Durable Object |
| `R12` | ¿La copia sirve? | restaurar en una base vacía (etapa 0, y cada mes) | mismas filas por tabla | arreglar antes de seguir: sin copia no hay etapa 1 |

## Riesgos

| Riesgo | Qué se hace |
|---|---|
| **El costo real no se conoce.** De 91 operaciones hay una portada, cargar un round, y la consulta de otra | en la etapa 1 se anota lo que costó cada una; ahí se decide |
| **El proyecto cambia rápido:** 82 commits solo el 16 de diciembre. Portar algo que se mueve es portarlo dos veces | se congela por grupo; las rondas automáticas siguen en pausa |
| **Una regla cambia al portarla y nadie lo nota.** Es el peor: cambia quién gana | cinco comparaciones distintas, y diez errores a propósito para probar que ven |
| **El mismo modelo escribe el código y lo revisa** | el juez es la suite que ya existía. Ojo: no es del todo ajena, porque `simulation/generator.py`, `chaos/invariants.py` y `chaos/rules.py` toman constantes y modelos de `app`; y un revisor sin contexto en cada PR |
| **Pacha viene de C++ y las reglas pasan a un lenguaje que usa menos** | `rules/` son funciones puras y chicas. Kike sí lo usa a diario |
| **Se queda a la mitad:** dos sistemas para siempre es peor que cualquiera de los dos | toda etapa deja `dev` funcionando. Si se abandona entre la 3 y la 6, se vuelve a Python con `RUTAS_A_PYTHON` y se borra `ts/`. Lo que no se hace es pasar a producción a medias |
| **Cloudflare se cae el día del torneo** | hasta la etapa 8, Render está de respaldo; después, el contenedor de TypeScript |
| **Se filtra un dato de un menor** en un registro, una copia o un aviso | registros automáticos apagados, copias cifradas, el repaso sin valores, la prueba de privacidad contra lo desplegado |
| **`SECRET_KEY` en dos lugares** | son los mismos permisos que hoy. Al apagar Render se cambia y todos vuelven a entrar |
| **`dev` agota las 100 CU-horas de Neon y suspende también a producción:** son por proyecto y las comparten las ramas **[L]** | separar proyectos antes de la etapa 2 |
| **El público usa `dev`:** un error de la mudanza se ve en el sitio publicado | la puerta previa primero; `RUTAS_A_PYTHON`; nada a menos de dos semanas de un torneo |
| **Las bibliotecas:** Hono 5 y `@hono/zod-openapi` son recientes | versiones fijas. Hono solo toca `routes/`; las reglas no lo conocen |

## Qué haría abandonar

- Que `R1` o `R2` fallen.
- Que portar las primeras diez operaciones cueste más de lo que Pacha quiere gastar.
- Que aparezca un torneo real cerca y Python, con el resumen, alcance. En local alcanzó.
- Que Kike no vaya a tocar el backend: la mitad de la ventaja de TypeScript es esa.
