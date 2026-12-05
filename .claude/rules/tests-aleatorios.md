---
paths:
  - "tests/simulation/**"
  - "tests/chaos/**"
---
# Pruebas al azar

- El oráculo y el simulador **no importan `app`**: deducen el resultado esperado de las reglas escritas en el backlog,
  no del código. Si importaran `category_mismatch` o el armado de llaves, una regla rota se confirmaría a sí misma. La
  única excepción son constantes de datos (la estructura de la Copa Diamante), y `test_simulation.py`, que parchea `generate_bracket` para sembrar el sorteo
  (ver DECISIONS 2026-12-04).
- Todo fallo se reproduce con una semilla. La semilla que falló una vez queda fija en la lista de regresión del
  simulador. En el caos (Hypothesis) un fallo se fija como test normal de la API con la secuencia mínima que imprime
  Hypothesis (README, «Modo caos»).
- Cada bloque nuevo suma al simulador sus acciones (lo que puede hacer un usuario) y sus invariantes (lo que siempre
  tiene que cumplirse). Un bloque sin eso no está terminado.
- La suite diaria corre pocas semillas (el simulador, hasta ~15 s); el CI y el cierre de una versión, muchas
  (`SIM_SEEDS`). En el caos la cantidad la controla `HYPOTHESIS_PROFILE`: el CI de PR usa `corto` (el de por defecto) y
  el cierre de una versión, `caos`.
- Las pruebas de concurrencia (`tests/chaos/`) necesitan Postgres: en SQLite se saltean.
