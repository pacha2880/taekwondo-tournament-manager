# Réplica C, vuelta 3

Medí con 0,5 CPU y la base a 2,4 ms. Guiones en `/tmp/c-3r/`.

## 1. Ataques

**A la A: su copia muestra datos viejos a quien acaba de guardar.** Dice que lo que lleva token no la usa. Pero la pantalla de la mesa pide el podio **sin** token: `getCategoryPodium` llama a `getPodiums` [C]. Imité sus pedidos tras cerrar 9 finales, sin correr Next [M, `podio.py`]:

| Servidor | Finales sin campeón en pantalla |
|---|---|
| Hoy | 0 de 9 |
| Con la copia | **9 de 9** |
| Copia y dos procesos | 9 de 9; se corrige a los 3,9 s (2 corridas) |

El admin no se refresca solo [C]: la mesa no vería al campeón hasta recargar. Dos líneas lo arreglan en un proceso: 0 de 9, con p95 al guardar de 95 y 118 ms en su carga más dura [M]. Con dos procesos no alcanzan [C].

**Su hueco del admin es mayor de lo que dice.** Una pestaña del torneo abierta cada 5 s sube el p95 al guardar a **742 y 936 ms** [M]. El ritmo es exagerado, pero cada apertura frena a las mesas. Su «quinto cambio» no es opcional.

Su página de hoy, a 20 por segundo, aguanta: 66 ms (1).

**A la B: su ventaja visible casi desaparece** [M, `guardar.py`, `rust.py`, dos corridas]:

| Guardar | p50, round 1 | p50, round que termina | p95 |
|---|---|---|---|
| Python hoy | 50 ms | 60 y 62 | 63 y 65 |
| Python con menos viajes | 22 ms | 30 y 31 | 32 y 36 |
| Rust | 16 ms | 19 y 20 | 22 |

Son unas 40 líneas de Python en lugar de `record_round`. En 1.500 acciones al azar dieron lo mismo que hoy; en 40 pares de celulares simultáneos, siempre un `201` y un `409` [M].

De sus 6 errores a propósito, 2 pasaron la suite y los vio **la comparación contra Python**. Cuando Python se apague, ese juez desaparece.

## 2. Lo que se dice contra mí

- **«La mesa no lo notará.»** Cierto. Contra Python afinado ahorra unos 25 ms, sin contar la red de Cloudflare.
- **«Un solo dueño.»** La fila bloqueada ya impide el round doble, aun con dos procesos [C].
- **«Volver un torneo solo.»** Me equivoqué: Python puede. Guardé sus combates y rounds en JSON (80 KB, 6 ms) y los repuse en 10 ms, con los otros torneos intactos [M, `copia_torneo.py`]. Vuelve a la última copia, no a cualquier segundo.

**Mi hueco mayor.** El objeto valdría su costo si en un torneo real pasara algo de esto:

1. Reinicios que paren a la mesa. Se abarata no publicando ese día.
2. Cientos de pantallas en vivo. Con 500 y 100 páginas por segundo, Python guardó con p95 de 145 y 202 ms; el objeto, 32 [M]. El frontend aún no usa `/live` [C].
3. Muchos torneos simultáneos que no quepan en un proceso.

Nadie lo mostró.

## 3. Concesiones

- Comparé contra un Python sin afinar: mi tabla exageraba.
- Mi prototipo no sirve podios [C]. Faltan además roles, ids y sombra.
- A acierta: publicar, resolver reglas y ensayar valen más que mudarse.
- B demostró que reescribir ya no es caro. Quita una objeción; no agrega un motivo.

## 4. Postura final: cambié

**No construir el objeto ahora.** Python en Render, con el plan de A corregido:

1. La copia, sin podios viejos tras una escritura.
2. El guardado con menos viajes: la mitad del tiempo.
3. El resumen también para el admin, con Kike.
4. Una copia por torneo cada pocos minutos.
5. Los demás cambios de A.

El objeto queda escrito como salida, primero para `/live`.

## 5. La prueba que decide

Una tarde con `dev` en Render Starter: cuatro mesas por guion, admin abierto, 500 pantallas de `/live`, una publicación y un reinicio.

- **A corregida**, si el p95 al guardar es de 100 ms o menos, ningún podio sale viejo y el reinicio cuesta menos de 10 s.
- **B**, solo si la CPU se llena con la copia y el resumen puestos.
- **C**, solo si fallan las pantallas o el reinicio, y un objeto desplegado pasa la misma prueba.

[S] Los umbrales son míos.
