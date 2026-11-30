# Cómo avanza un torneo en el sistema

Cada torneo pasa por 5 momentos, siempre en este orden y sin volver atrás:

**En preparación → Inscripciones abiertas → Pesaje → En curso → Finalizado**

## 1. En preparación

- El torneo todavía no se ve en la página pública.
- El organizador arma las categorías: grupos de grado, edades y pesos.
- Para abrir las inscripciones hay que poner una fecha límite de inscripción.

## 2. Inscripciones abiertas

- El torneo ya se ve en la página pública, pero la lista de inscritos todavía no.
- Se puede inscribir y retirar atletas. Cada atleta entra solo en la categoría que le corresponde por género, edad,
  grado y peso, y en una sola categoría por torneo.
- La fecha límite se puede mover mientras no haya llegado.
- **Cuando llega la fecha límite, las inscripciones se cierran solas y empieza el pesaje.**

## 3. Pesaje

- La lista de inscritos se hace pública.
- Se anota el peso de cada competidor. Si entra en su categoría, queda habilitado.
- Si no entra, el organizador decide: le da un segundo pesaje o lo descalifica directamente.
- Si en el segundo pesaje tampoco entra, queda descalificado. No hay tolerancia de peso y no se lo pasa a otra
  categoría.
- Festival (hasta 9 años) no se pesa.
- El organizador inicia el torneo cuando termina el pesaje.

## 4. En curso

- Al iniciar, **quien no se pesó queda como «no se presentó»** (para la llave cuenta como descalificado), y el sistema muestra la lista de los que no se pesaron.
- Se sortean todas las llaves juntas.
- En la primera ronda se evita que se enfrenten compañeros del mismo club, salvo que no haya otra opción.
- Los descalificados aparecen en la llave, marcados. El sorteo intenta que a cada uno le toque contra alguien
  habilitado.
- **Combates:** en cada round se anotan los puntos de la pelea. Una pelea también se puede ganar sin pelear, si el
  rival está descalificado. Si se enfrentan dos descalificados, ninguno gana, y el que los espera en la ronda siguiente
  avanza sin pelear.
- Si todos los competidores de una categoría quedan descalificados, esa categoría no tiene ganador.
- **Sin pelea:** el que quedó solo en su categoría (el único inscrito, o el único que quedó cuando los demás fueron
  descalificados en el pesaje) es campeón sin pelear. En puntos, el que ganó una llave suma 7 como oro; solo el único
  inscrito de su categoría suma el punto de «sin pelea». Si su rival pasó el pesaje pero no se presentó a pelear, no
  cuenta como «sin pelea»: es un campeón normal.
- **Festival:** el sistema muestra la lista de varones y la de damas. Los combates se organizan en persona y no se
  registran. Todos llevan medalla de oro en el evento (no salen en el podio de la API; cada niño suma sus puntos al ranking).
- **Exhibición:** los que quedaron sin pelea pueden pelear en llaves de exhibición que arma el organizador.

## 5. Finalizado

- Solo se puede finalizar cuando todos los combates terminaron.
- Los resultados quedan como definitivos.

## Medallas y puntos por club

- **Medallas:** oro al ganador de la final, plata al que perdió la final y un solo bronce, para el semifinalista que
  perdió peleando con el campeón (si el campeón no peleó su semifinal, el que perdió peleando la otra).
- **Si alguien no se presenta a pelear:** en la final igual lleva plata (llegó a la final); en una semifinal, el bronce
  va al que perdió peleando la otra semifinal; si no hubo ninguna semifinal peleada (por ejemplo, con un pase directo),
  el que se retiró igual lleva bronce. Los descalificados del pesaje nunca llevan medalla.
- **Puntos por club:** oro 7, plata 3, bronce 1, y 1 punto por cada competidor que estaba solo en su categoría (único
  inscrito). El campeón de una llave suma 7 aunque sus rivales hayan quedado descalificados en el pesaje (y puede ir
  a exhibición).
- En Festival todos son oro: cada niño suma 7 puntos a su club (no aparece en el podio de la API).
- Las llaves de exhibición no suman.
- Una categoría sin ganador no da puntos a nadie.
