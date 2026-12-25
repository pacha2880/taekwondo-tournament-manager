# Réplica B: el núcleo de reglas se queda, Rust no

## Mi duda mayor, contestada

Escribí el mismo núcleo en Python puro y lo pasé por mi comparador [M]:

| | Rust | Python |
|---|---|---|
| Líneas | 319 | 335 |
| Diferencias con hoy | 0 en 453.000 acciones | 0 en 198.000 |
| Avisos al agregar «expulsado» | 7 | **7**, con mypy y pyright |
| Errores a propósito vistos | 8 de 8 | 8 de 8 |

Yo decía que Python lograría «parte» de los avisos. Los logra todos.

A Rust le quedan dos ventajas:

- **Avisa sin configurar nada.** Python necesita mypy o pyright en el CI, que hoy no están [C].
- **Una sola fuente para servidor y celular.** Pero lo que el celular necesita (round, retiro, avance, walkover) son **53 líneas de TypeScript**, con cero diferencias en 130.000 acciones [M].

No alcanza.

## ¿La mala señal impide cargar?

No encontré evidencia. `docs/DECISIONS.md` y el commit `0076c85` hablan de rounds **reenviados** al perderse la respuesta, y `round_number` ya lo resuelve [C]. `docs/BACKLOG.md` solo ofrece un CSV «por si se corta internet», «sin pedido» [C].

Sí hay un hueco más barato. `match-score-form.tsx` llama a `addRound` sin `try/catch` [C], y React dice que un error ahí [muestra el Error Boundary](https://react.dev/reference/react/useActionState) [L]. Sin red al guardar, la mesa vería «Algo salió mal» y perdería los puntos escritos [S: no lo probé en un navegador].

Un corte corto tampoco exige el núcleo: en el torneo de prueba, cada área tiene de 10 a 18 combates con ambos atletas definidos [M]. A 10 minutos cada uno, el valor de fábrica [C], es más de hora y media. Al final serán menos [S].

## Contra A

Repetí su caso de 20 páginas: p95 al guardar de 88 ms con la foto y 87 con el resumen; la página, 115 contra 76 [M]. Su número aguanta: la foto no mejora nada para la mesa.

A contesta que gana «por cubrir todas las páginas con un diseño». **Eso no aguanta** [M]:

| Página | Servidos por la foto | Sin foto | Con foto |
|---|---|---|---|
| Pesaje | **2 de 129** | 2,2–2,4 s | 2,6–2,7 s |
| Una llave | 3 de 5 | 0,10 s | 0,02–0,03 s |

Falta `/categories/{id}/registrants`. Se puede agregar, pero la foto crece. Contar inscritos en el resumen lo resuelve con menos piezas [S].

## Contra C

Repetí su tabla dos veces: p95 de 83 y 74 ms por el borde, y de 67 y 67 con el resumen; 138 y 140 lecturas contra 57 y 57 [M]. Sus números aguantan, y gana el resumen, como C admite.

Le queda la caída de Render. Pero ahí la mesa no guarda: el público vería un torneo detenido. Para un reinicio, que A midió en 2,4 s, basta que Kike conserve el último dato bueno, sin otra copia de nombres de menores. C solo gana en caídas largas, y nadie mostró una.

## Lo que dicen contra mí

Que no arreglo la lectura: cierto, y va antes. Que se puede conservar Python: también.

## Concesiones

- Descarto hoy el servidor en Rust: no puedo nombrar un problema que resuelva.
- PyO3 y WebAssembly sobran.
- El resumen en SQL es mejor primer paso que todo mi plan.

## Postura final

1. Render Starter, límite de pedidos, vigilante que duerma y publicar lo pendiente.
2. Resumen en SQL, con inscritos, y último dato bueno en el sitio público.
3. Kike atrapa el error del formulario y conserva el round hasta recibir `201` o `409`.
4. **Núcleo puro en Python**, con tipos y comparador en el CI, **antes** de tocar las medallas en duda. Esto defiendo de B.
5. Reglas en TypeScript solo si un torneo muestra cortes largos. Rust, solo si mantener dos copias falla de verdad.

## La prueba más barata

Un ensayo de una hora en el local, con el resumen puesto: cuatro celulares, diez minutos en modo avión y Render detenido otros diez. Además, una semana de registros por ruta.

- La mesa agota los combates listos: reglas en el celular.
- A Abel le molesta la caída aun con el último dato bueno: C.
- La mayoría de los pedidos públicos cae fuera del resumen: A.
- Nada de eso: bastan los pasos 1 a 4.
