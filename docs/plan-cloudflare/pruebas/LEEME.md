# Pruebas de este plan

Bocetos para comprobar ideas. **No son el código de la mudanza.** Corrieron el 26 y 27 de diciembre de 2026 en local: Postgres 16, Python 3.10, Node 22 y el `workerd` de
`wrangler dev` 4.177. Nada tocó Cloudflare, Neon ni Render.

| Carpeta | Pregunta | Respuesta |
|---|---|---|
| `mudanza/` | ¿El esquema entra en un Durable Object? ¿Las pruebas de hoy pueden usar esa base? ¿Los datos van y vuelven? ¿Se puede cerrar la escritura sin tocar la app? | sí a las cuatro; números en `LEEME.md` e `igualdad.md` |
| `andamio/` | ¿Se puede juzgar una ruta en TypeScript cuando el resto sigue en Python, sobre el mismo objeto? | sí: 64 de 64, con 212 rounds guardados por TypeScript |
| `dos-lados/` | ¿Las mismas reglas y consultas corren en el objeto y en Node? | sí: 162 rounds, mismas respuestas y tablas |
| `juez/` | ¿La suite de hoy puede juzgar a un servidor de afuera? | sí: 391 de 398, más 62 del simulador y 23 de carreras |
| `sorteo/` | ¿El sorteo se puede comparar exacto? | sí: 20.000, ninguno distinto |
| `claves/` | ¿Cuánto cuesta una contraseña en `workerd`? | 307 ms como hoy, 79 con 19 MiB |

## Repetirlas

Los guiones tienen escritas las rutas de la máquina donde corrieron: `/home/claude/work` con `venv/` (`requirements-dev.txt`), y Postgres en el puerto 5433 con el usuario `taekwondo`.
Todos necesitan este repo y su propia carpeta en `PYTHONPATH`.

- **`mudanza/`:**
  - `python esquema.py > src/esquema.sql` saca el esquema de los modelos; `objeto.ts` va en `src/index.ts` y se levanta con `wrangler dev --port 9700`.
  - `OBJETO_URL=http://127.0.0.1:9700 pytest -p en_objeto …` corre la suite con la app de hoy guardando en el objeto. `remota.py` es el controlador, y para deshacer una transacción por HTTP guarda y repone
    las tablas: sirve para probar, no para nada más.
  - `pytest -p ida_vuelta …` con `DATABASE_URL`, `VUELTA_URL` y `SALIDA` muda la base que dejó cada prueba a SQLite y de vuelta, y compara.
  - `por_objeto.py` hace el viaje entero, pasando por el objeto, con una base sembrada por `debate/medidas/sembrar.py`.
  - `psql -v base=NOMBRE -f cerrar.sql` cierra las escrituras y `abrir.sql` las devuelve.
- **`andamio/`:** `index.ts` en `src/`, con `esquema.sql` y los mismos archivos que usa `dos-lados/`, sin las dos menciones a `version_torneo` y con la hora como último dato de `record`. `mezcla.sh` levanta el Worker, un uvicorn de `andamio.py` sobre la copia del repo de `juez/`, y la
  suite.
- **`dos-lados/`:** va en `src/` junto a los otros archivos de `debate/prototipos/typescript/objeto/src/`, con dos cambios en ellos: la hora con el formato del esquema nuevo, y `json(…)` alrededor de las listas anidadas de
  `FOTO`, que Node devolvía como texto. `corre.ts` juega en Node; `index.ts`, en el objeto. `ky.ts` prueba `kysely` sin conexión.
- **`juez/`:** aplicar `tests.diff` en una copia del repo, poner ahí `externo.py`, crear un par RSA (`k.pem.priv` y `k.pem`) y una base `tkd`. Después, `./corre.sh 10 tests/test_api_matches.py`: el número elige puertos y base.
  `test_privacy.py` se cuelga en su primera prueba, por lo que cuenta `igualdad.md`.
- **`sorteo/`:** `python graba.py RUTA_DEL_REPO` escribe `casos.jsonl`; `node compara.ts` lo repite. `sorteo.ts` sirve de punto de partida para `rules/draw.ts`.
- **`claves/`:** `claves.ts` en un Worker local con `argon2-wasm-edge` y la regla `CompiledWasm` para `*.wasm`; `claves.py` lo mide.
