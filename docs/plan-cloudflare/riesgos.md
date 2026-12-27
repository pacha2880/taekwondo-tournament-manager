# Riesgos y lo que nadie probó

## Pruebas que faltan

Contra lo desplegado. `R1` a `R4`, `R6` y `R7` en la etapa 1, con datos inventados; `R5` y `R8` a `R10`, en la 3. Los umbrales son propuestas.

| | Duda | Prueba | Pasa con | Si falla |
|---|---|---|---|---|
| `R1` | ¿De verdad entra uno por vez? | el mismo round desde dos clientes, 200 veces, y dos semifinales de una llave a la vez, 50 veces | siempre un `201` y un `409`; los dos ganadores en la final | hay un `await` en el medio: se busca. El diseño no depende de nada más |
| `R2` | ¿Se pierde algo si el objeto se muere? | publicar una versión nueva diez veces mientras se guardan rounds | todo round con `201` está; lo cortado da 503 y se puede reenviar | se para: es la base de todo el plan |
| `R3` | ¿Cuánto tarda con la red real? | guardar 200 rounds desde una función de Vercel, o desde GitHub Actions si Kike no puede | p95 de 150 ms o menos | crear otro con otro nombre, hasta tres, para que quede al este; después, `locationHint: "enam"` en lugar de la jurisdicción |
| `R4` | ¿Cuánta gente aguanta un solo objeto? El límite que publican es de unos 1.000 pedidos por segundo **[L]**, y una página de hoy hace 61 | 5, 10, 20 y 40 páginas por segundo durante cinco minutos, con cuatro mesas guardando; y 100, que son 500 personas refrescando cada 5 s | con 20, sin errores y el guardado con p95 de 500 ms o menos. Se anota hasta cuánto llegó | si no llega a 100, antes de la etapa 4 el Worker guarda un segundo en su memoria las respuestas públicas sin token. No cambia el contrato y son pocas líneas. Se mide otra vez y se le dice a Pacha el tope. Si con eso no pasa ni 20, se le propone adelantar el resumen por torneo |
| `R5` | ¿Un torneo grande frena a los demás? | iniciar uno de 300 inscritos mientras otro guarda rounds | iniciar, 1 s o menos; nadie espera más que eso | escribir por lotes dentro de la misma transacción |
| `R6` | ¿Entran las contraseñas? | diez ingresos seguidos y cuatro a la vez, con el costo de hoy | todos responden, sin reinicios por memoria | bajar el costo a 19 MiB y que el equipo estrene contraseña el día del cambio |
| `R7` | ¿Se vuelve a una versión anterior rápido? | publicar una versión rota y deshacer | menos de un minuto | avisar que un error se ve ese tiempo |
| `R8` | ¿Aguanta `/live` a 300 pantallas? | 300 flujos abiertos diez minutos con un round por segundo | todas reciben el cambio, p95 de 2 s o menos; el guardado no empeora | la web todavía no lo usa **[C]**: no frena el cambio, pero se avisa |
| `R9` | ¿La copia de la noche sirve? | bajarla, descifrarla y levantar `entry/node.ts` con ella; y cargarla con `vuelta` en una rama de Neon. Lo mismo con el `.sqlite` que baja `cf` | mismas filas en las 19 tablas | sin copia no hay cambio |
| `R10` | ¿Sale el correo? | en `torneos-api-dev`, un torneo inventado que cierra a una hora fija, con el correo de Pacha | uno solo, en un minuto | revisar la alarma antes del cambio |

## Riesgos

| Riesgo | Qué se hace |
|---|---|
| **Se cambia todo de una vez.** Es el precio de mover también la base: Python no puede leer la nueva | dos ensayos completos con copias, la vuelta practicada, y Render y Neon intactos hasta pasar un torneo |
| **Volver atrás después de escribir depende de un guion** | se practica en la etapa 3 y se corre cada semana en la 5 contra una rama de Neon |
| **Un ensayo le escribe a las familias** | sin la clave de Brevo hasta la noche del cambio; el objeto nace cerrado y su alarma no hace nada |
| **Una regla cambia al portarla y nadie lo nota.** Es el peor: cambia quién gana | seis comparaciones distintas, y diez errores a propósito para probar que ven |
| **Todo en un objeto:** un error o una restauración toca a todos los torneos | copia cada noche; `restaurar` a un minuto exacto, solo si el daño es peor que lo que se pierde. Para un dato suelto, se lo corrige a mano mirando la copia |
| **El costo real de portar no se conoce.** Hay cuatro operaciones de prueba de 91 | en la etapa 1 se anota lo que costó cada una y se le dice a Pacha antes de seguir |
| **El proyecto cambia rápido:** 82 commits solo el 16 de diciembre | reglas congeladas desde la etapa 2; las rondas automáticas siguen en pausa |
| **Se queda a la mitad** | hasta la etapa 4 no hay nada publicado: abandonar es borrar una rama y dos Workers |
| **El mismo modelo escribe el código y lo revisa** | el juez es la suite que ya existía. Ojo: no es del todo ajena, porque `simulation/generator.py`, `chaos/invariants.py` y `chaos/rules.py` toman constantes y modelos de `app`; y un revisor sin contexto en cada PR |
| **Queda más atado a Cloudflare** | la misma suite corre en Node sobre un archivo SQLite en cada PR; los datos salen en un archivo SQLite común |
| **Cloudflare se cae el día del torneo** | hasta la etapa 6, `vuelta` carga en Neon la copia que Pacha bajó a su PC antes del torneo, y Render contesta. Después, `entry/node.ts` con esa copia en cualquier máquina. La de la noche está en R2, que es de Cloudflare y puede caerse junto. En los dos casos se pierde lo del día: la mesa anota en papel, como hoy si se cae Render |
| **Se filtra un dato de un menor** en un registro, una copia, un ensayo o la ruta de importar | registros automáticos apagados, copias cifradas, objetos de ensayo vaciados al terminar, `LLAVE_DE_MUDANZA` larga, registrada y quitada al fin de la etapa 5, la prueba de privacidad contra lo desplegado |
| **El público usa `dev`** | nada se une a `dev` hasta la etapa 6, y Render sigue contestando hasta la noche del cambio |
| **Unir a `main` despierta a Render,** que migra la base de producción al arrancar | suspender Render antes de unir (etapa 6) |
| **Pacha viene de C++ y las reglas pasan a un lenguaje que usa menos** | `rules/` son funciones puras y chicas. Kike sí lo usa a diario |
| **Las bibliotecas:** Hono 5 y `@hono/zod-openapi` son recientes | versiones fijas. Hono solo toca `routes/`; las reglas no lo conocen |

## Qué haría parar

- Que `R2` falle, o que `R3` y `R4` sigan fallando después de lo que dice su última columna. Se para en la etapa 1, con cuatro operaciones hechas, y se le cuenta a Pacha.
- Que los datos no vuelvan iguales en un ensayo.
- Que aparezca un torneo real cerca: no se cancela, se corre la fecha.
