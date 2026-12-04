---
paths:
  - "tests/simulation/**"
  - "tests/chaos/**"
---
# Pruebas al azar

- El oráculo y el simulador **no importan `app`**: deducen el resultado esperado de las reglas escritas en el backlog,
  no del código. Si importaran `category_mismatch` o el armado de llaves, una regla rota se confirmaría a sí misma. La
  única excepción son constantes de datos (la estructura de la Copa Diamante).
- Todo fallo se reproduce con una semilla. La semilla que falló una vez queda fija en la lista de regresión del
  simulador.
- Cada bloque nuevo suma al simulador sus acciones (lo que puede hacer un usuario) y sus invariantes (lo que siempre
  tiene que cumplirse). Un bloque sin eso no está terminado.
- La suite diaria corre pocas semillas (que no pase de unos segundos); el CI y el cierre de una versión, muchas
  (`SIM_SEEDS`).
- Las pruebas de concurrencia (`tests/chaos/`) necesitan Postgres: en SQLite se saltean.
