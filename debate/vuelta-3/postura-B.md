# Postura B, vuelta 3: reescribir todo en Rust, ahora

## Tesis

Reescribir ya no es caro, y esperar solo lo encarece. Lo medí con una pieza difícil. Rust compra un servidor más chico y más estricto para los próximos años. **No compra algo que la mesa o el público vayan a notar:** si ese es el criterio, mi tesis pierde.

## Lo que porté

**[M]** Código en `/tmp/b-3/rs`; 27 minutos hasta lanzar la suite entera.

- **El contrato, una vez para casi todas las rutas.** `contrato.rs` y dos archivos de apoyo, 510 líneas, leen un `openapi.json` congelado y validan con él. Contra FastAPI: 14.886 pedidos en 89 de 91 operaciones, 30 distintos (0,2 %), todos por `NaN`, que no es JSON válido. Faltan las dos de `/live`.
- **Poomsae, podios y ranking, con Festival:** 8 operaciones. Las reglas ocupan 273 líneas en lugar de 320, con 1,4 veces más texto. Las tres lecturas públicas dieron 2.375 respuestas iguales byte a byte, con pesajes y puntajes al azar.
- **La suite de hoy sirve de juez.** Un complemento de pytest manda esas rutas a Rust y el resto a Python, sobre el mismo Postgres: pasan 506 de 507. Falla la del token de Firebase, que no porté. De las 467 pruebas fuera del caos, 384 no llaman ni parchean piezas internas.
- **El juez no ve todo.** De 6 errores metidos a propósito, 2 pasaron la suite entera. La comparación directa contra Python vio esos 2.

**[S]** Es cerca del 9 % de `app/services/`. El resto serían de 10 a 15 sesiones parecidas, más la revisión.

## Plan

1. Publicar 0.14.0 en Python: nada de esto debe demorarla.
2. Correr la suite en Postgres y sumar la comparación directa.
3. Portar por recurso en una rama: lecturas, llaves y cola, inscripciones, cuentas y correos. Mientras dura, congelar las funciones nuevas.
4. Cambiar todo junto: el `/live` de Python no se entera de lo que escribe Rust **[M, `hechos.md` 12]**.
5. Ensayar un torneo con la mesa. Python queda listo para volver.

## Costo de vivir

**Lo que temía y no apareció [M].** Con el proyecto inflado con copias a 4.666 líneas y 2 núcleos, revisar un cambio tarda 0,9 s; compilarlo, 3,3 s; publicar desde cero, 95 s.

**Lo que se pierde.**

- **El contrato deja de salir del código.** Habría que editar a mano un JSON de 226 KB que el compilador no une con los tipos. Escribí mal el nombre de un modelo, compiló, y una regla de la cola desapareció. Solo la comparación lo vio **[M]**.
- SQLAlchemy se cambia por SQL a mano. Alembic puede quedarse.
- Las 13.000 líneas de pruebas siguen en Python: dos lenguajes en el repo.

**Lo que se gana.** SQL revisado al compilar, a cambio de tener una base para compilar **[M]**. Estados de combate imposibles que no se pueden escribir **[C]**. Podios con 0,9 ms de CPU en lugar de 30 **[M]**. Arranque de 0,03 s contra 1,7 **[M, `hechos.md` 12]**.

## Qué gana cada uno

- **Mesa:** guardar un round baja de unos 70 ms a 23 **[M, `hechos.md` 12]**, por hacer menos viajes a la base. Python puede copiarlo.
- **Público:** los podios bajan de 49 a 21 ms, con la base a 2,4 ms **[M]**. No se nota.
- **Kike y Abel:** nada visible.
- **Pacha:** un compilador que revisa lo que escriben los agentes, en un lenguaje cercano al C++ que conoce.

## Qué no resuelve

**La página pública de hoy.** Serví sus 58 llaves desde Rust, con 0,5 CPU, 15 conexiones y la base a 2,4 ms. A 5 páginas por segundo tardó 0,12 s. A 10 se quedó en unas 8, **con la CPU al 24 %** (dos corridas) **[M]**. Manda la espera de la base. Una foto en memoria en Python sirve 300 **[M, `hechos.md` 11]**, y Rust también la necesitaría.

Tampoco la señal de la mesa ni las reglas en duda.

## Riesgos

- El peor: una regla mal portada que nadie vea hasta un torneo real.
- 401 commits en dos meses **[M, `hechos.md` 7]**: sin congelar, el port persigue un blanco móvil.
- Firebase, correos, `/live`, sorteo y estructura de categorías siguen sin portar.

## El número que la debilita

Rust habría evitado 7 de 50 errores **[M, `hechos.md` 10]**. Junto con 8 páginas por segundo contra 300, dice que mejora más el diseño de los datos que el lenguaje. Mis medidas quitan el costo como argumento en contra. **No prueban que convenga.**

## Qué me haría abandonarla

- Un torneo a menos de dos meses.
- Que Pacha no quiera congelar las funciones nuevas.
- Que, con la foto y el SQL a mano ya puestos en Python, nadie nombre un problema que quede.
