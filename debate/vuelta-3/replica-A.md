# Réplica A, vuelta 3: el mínimo era otro

[M] va con 0,5 CPU, base a 2,4 ms y cuatro mesas guardando cada segundo; una corrida si no digo más. Guiones en `/tmp/a-3r/`.

## 1. Ataques

**A B.** Repetí su número débil: a 10 páginas por segundo sirve unas 6, con la CPU al 20 % [M, dos veces]. Aguanta, pero no es un límite de Rust: el prototipo comprueba la conexión antes de cada consulta. Quité eso con una línea y sirvió las 10, con p50 de 91 ms. La forma de pedir pesa más que el lenguaje.

Contra «esperar encarece»: 2 de sus 6 errores metidos solo los vio la comparación con Python. **Ese juez desaparece con Python**, y el contrato deja de salir del código: costos permanentes a cambio de nada que alguien note.

**A C.** Sus 5 ms contra 70 miden solo el `POST`. Después, la página de la mesa se recarga con cinco lecturas; el objeto sirve una, la llave [C, `categorias/[id]/page.tsx`, `index.ts`]. En Python, guardar y recargar tarda 146 ms, unos 55 del guardado [M]: el resto seguiría en Python, sobre una copia. Y el día pasa a depender también de Cloudflare.

Su reinicio casi invisible se puede acercar: con dos procesos de Python maté uno seis veces, entre pedidos: 72 rounds, cero perdidos, 188 ms de espera máxima [M]. Pero así `/live` y mi copia no ven lo que escribe el otro. Ahí C tiene razón.

## 2. Mi hueco era peor

**El admin rompe mi plan aun sin público** [M], con una carga de su página cada 10 s:

| Servidor | p95 al guardar | p95 de guardar y recargar |
|---|---|---|
| Sin admin | 65 ms | 249 ms |
| Hoy | **836 y 831 ms** | **1.692 ms** |
| Inscripciones juntas | 766 ms | – |
| Además, a lo sumo 3 lecturas a la vez | 92 y 110 ms | **865 ms** |
| Inscripciones juntas y resumen | 64 ms | 232 ms |

**La copia sobre las 61 llamadas no alcanza.** Con 20 páginas por segundo, guardar y recargar tuvo una **mediana de 1.036 ms**; con cada mesa guardando cada 8 s, 1.082 (15 rounds). Cada round obliga a renovar 61 copias justo cuando la mesa recarga. Con resumen y copia, a 20 y 40 páginas: 155 y 158 ms. Con resumen sin copia: 6.235 [M].

**La copia mostraba algo viejo donde importa.** El podio de la mesa y del acta se pide sin token [C, `getCategoryPodium`]. Tras el último round salió el anterior en **6 de 6**, y esa página no se refresca sola. Ahora podios y ranking valen solo si nadie escribió: 0 de 6. Son 81 líneas, no 68.

Lo demás [M]:

- Un borrador no se filtró: sin token, `404`. Los errores no se guardan [C].
- Un nombre corregido se vio viejo 1 s, y a los 3,5 s en una visita suelta. Con la base cortada seguía a los 14 s y podía llegar a 120. Lo bajo a 30.
- Llena: 144 MB. Hay 3.760 direcciones y 500 lugares: con un rastreador rápido, el público espera 2,8 s.

## 3. Concedo

- «Sin Kike y sin tocar el contrato» era falso.
- A B: abaratar los podios vale, porque los piden la mesa y el acta. Basta SQL.
- A C: un dueño único por torneo es mejor diseño que mi copia, que exige un solo proceso.

## 4. Postura final

Python en Render, y parar, con otro orden:

1. **Resumen**, unas 35 líneas, usado por Kike en la página pública **y en la del admin**.
2. **Inscripciones juntas.**
3. **Copia corta**, con la regla de podios.
4. Vigilante cada hora, y puntos que no se pierden sin señal.

Mientras Kike no lo use, a lo sumo 3 lecturas a la vez. No a Rust ni al objeto: lo que se nota sale de quitar las 58 llamadas, y eso se hace en Python.

## 5. La prueba que decide

Una tarde: cuatro celulares, el admin abierto y veinte personas mirando. Se mide **desde tocar Guardar hasta ver el round**.

- Menos de 300 ms en el servidor: gana A y se para.
- Más, por viajes a la base aun con SQL a mano: gana C. Por CPU: gana B.
- Si un reinicio frena a la mesa, C merece su prueba en sombra.
