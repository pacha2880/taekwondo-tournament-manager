# Pruebas de este plan

Bocetos para comprobar cuatro ideas. **No son el código de la mudanza.** Corrieron el 26 de diciembre de 2026 en local, con Postgres 16, Python
3.10 y Node 22; `workerd` es el de `wrangler dev` 4.177, con Hyperdrive simulado: pasa la conexión sin agrupar.

| Carpeta | Pregunta | Respuesta |
|---|---|---|
| `juez/` | ¿La suite de hoy puede juzgar a un servidor de afuera? | sí: 391 de 398, más 62 del simulador y 23 de carreras |
| `puerta/` | ¿Un Worker puede contestar una parte y pasar el resto? ¿El mismo código corre en Node? | sí: 61 de 61 en los dos, y 23 de 23 en carreras |
| `sorteo/` | ¿El sorteo se puede comparar exacto? | sí: 20.000, ninguno distinto |
| `claves/` | ¿Cuánto cuesta una contraseña en `workerd`? | 307 ms como hoy, 79 con 19 MiB |

## Repetirlas

Los guiones esperan esta disposición, con cualquier carpeta en lugar de `/home/claude/work`: `venv/` con `requirements-dev.txt`, `juez/repo/` con una
copia de este repo y `ts/` con `debate/prototipos/typescript/` de la rama `debate/futuro-backend`.

- **`juez/`:** aplicar `tests.diff` en la copia, poner ahí `externo.py`, crear un par RSA (`k.pem.priv` y `k.pem`) y una base `tkd` en el puerto 5433
  con el usuario `taekwondo`. Después, `./corre.sh 10 tests/test_api_matches.py`: el número elige puertos y base, así que se pueden correr varios
  a la vez. `test_privacy.py` se cuelga en su primera prueba, por lo que cuenta `igualdad.md`.
- **`puerta/`:** copiar `puerta.ts` y `nodo.ts` a `ts/src/`, instalar además `wrangler`, `tsx` y `@hono/node-server` y, en `ts/src/almacen.ts`, hacer que la hora
  salga de `globalThis.testNow` si existe. Después, `./puerta.sh 60 node …` o `./puerta.sh 61 workerd …`.
- **`sorteo/`:** `python graba.py RUTA_DEL_REPO` escribe `casos.jsonl`; `node compara.ts` lo repite. `sorteo.ts` sirve de punto de partida para `rules/draw.ts`.
- **`claves/`:** `claves.ts` en un Worker local con `argon2-wasm-edge` y la regla `CompiledWasm` para `*.wasm`; `claves.py` lo mide.
