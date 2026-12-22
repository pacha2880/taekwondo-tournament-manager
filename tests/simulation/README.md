# Simulador

Juega torneos al azar por la API y revisa después de cada paso lo que siempre tiene que cumplirse. Todo sale de una semilla:
la misma semilla repite el mismo torneo, y un fallo imprime el comando para reproducirlo.

- `generator.py` arma el torneo a partir de la semilla; `driver.py` lo juega etapa por etapa.
- `*_actions.py`, `corrections.py`, `phases.py` y `reads.py` suman lo que hace cada persona.
- `*invariants.py` son el oráculo: funciones puras sobre el JSON de la API. `expected_*` calcula lo que debería responder y
  `check_*` falla con el porqué.
- Los demás `test_*_simulation.py` son simuladores chicos de un solo tema: cuentas, roles, equipo, poomsae, correos.

**El oráculo deduce las reglas de `docs/API.md`, nunca de `app/`:** si importara el código, una regla rota se confirmaría a sí
misma. Lo vigila `tests/test_repo_rules.py`.

## Sumar una acción

1. Un método en el simulador que corresponda, llamado desde su etapa, con `self.api.post/get/call(..., expected=<código>)`.
2. Lo que se sortea sale de `self.rng`. Una acción nueva usa su propio `rng`, para no cambiar lo que ya sorteó cada semilla.
3. Lo que siempre se cumple después de esa acción va en un `check_*`, con un código corto (`Q2`) y los datos del caso en el
   mensaje.

Una semilla que falló se agrega a `regression_seeds.txt` y corre siempre.
