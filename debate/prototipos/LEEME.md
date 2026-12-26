# Prototipos

Sirven para medir, no para publicar. Escritos durante el debate, algunos con prisa.

- `consultas.sql`, `python_afinado/`, `rust/`, `rust_workers/`: las mismas lecturas en cuatro formas (`hechos.md`, sección 6).
- `foto/` (vuelta 2, A): la foto pública por torneo. Sus guiones esperan estar en `/tmp/a-2`: `cp -r foto /tmp/a-2` y sumar los de `../medidas/`.
- `reglas_rust/` (vuelta 2, B): reglas de combate, llave y podio en Rust, la comparación contra Python (`py/repite.py`) y `POST /matches/{id}/rounds` entero. Esperan estar en `/tmp/b-2`, con
  `CARGO_TARGET_DIR=/tmp/b-2/target`; `dos.py` y `junto.py` piden una base molde `tkd_b_molde` copiada de `tkd`.
- `borde/` (vuelta 2, C): un Worker con Durable Object delante de Render. Espera estar en `/tmp/c-2`, con `medidas/` adentro. `SECRETO = "local"` es un valor de prueba.
- `foto/corregida/` (réplica de A): la misma foto con la versión leída de Postgres, para que dos procesos se enteren.
- `nucleo_python/` (réplica de B): el mismo núcleo de reglas en Python puro con `assert_never`, y las 53 líneas de TypeScript para el celular. Usa `repite.py` y el comparador de `reglas_rust/`.
- `avalancha/` (réplica de C): páginas a ritmo fijo contra Python y contra el borde; `resultados.jsonl` tiene todas las corridas.
- `copia/` (vuelta 3, A): 68 líneas que guardan un momento cada respuesta pública (`copia.py`) y sus medidas (`corre.py`, `r.jsonl`; `r1.jsonl` es de versiones anteriores). Espera estar en `/tmp/a-3`.
- `rust_todo/` (vuelta 3, B): validador del OpenAPI y poomsae, podios y ranking en Rust, con la suite corriendo contra los dos (`suite.sh`). Espera estar en `/tmp/b-3`.
- `objeto/` (vuelta 3, C): un Durable Object por torneo, con copia a Postgres. Espera estar en `/tmp/c-3`.
- `copia/corregida/` (réplica de A): la copia que no guarda podios viejos (`copia_podio.py`; la de la carpeta de arriba **sí los muestra viejos**), el resumen por categoría (`avance.py`), la carga del admin y la recarga de la
  mesa. Espera estar en `/tmp/fin`, con los auxiliares de `../medidas/` y `publico.mjs` de `copia/`.
- `panel/` (réplica de B): el panel del admin y el acta con el podio viejo. `guardar_rapido/` (réplica de C): el guardado con menos viajes y la copia de un solo torneo. Esperan `/tmp/b-3r` y `/tmp/c-3r`, con los
  auxiliares de `../medidas/` y `../copia/`.
- `typescript/` (cuarto debate, T): `POST /matches/{id}/rounds` y categorías en TypeScript con `pg`; `pileta.mjs` imita a Hyperdrive. Espera estar en `/tmp/t-4`.
- `rust_objeto/` (cuarto debate, R): todos los datos en un Durable Object con SQLite, en Rust, y la ida y vuelta a Postgres (`py/pasa.py`). Usa las reglas de `reglas_rust/`. Espera estar en `/tmp/r-4`; la clave
  RSA de prueba no se guardó: se genera otra.
- `python_worker/` (cuarto debate, P): lo que cambiaría en `app/` para Python Workers (`port.diff`), sin haber corrido allí, y las pruebas por pgbouncer. Espera estar en `/tmp/p-4`.
- `typescript/objeto/` (réplica de R): la rebanada de Rust llevada a TypeScript dentro del mismo Durable Object. Espera `/tmp/r-4r/ts`.
- `wasm_python/` (réplica de P): el FastAPI de este repo dentro de Pyodide, en Node, con SQLite y con Postgres por `pg8000`. Espera `/tmp/p-4r`, `npm install` y las ruedas de Pyodide.
- `copia/corregida/cierre.py`, `cierre_paginas.py` y `cierre_mezcla.py`: la comparación de cierre, con cada cambio por separado (`r_cierre.jsonl`). `final.py` y `final_suave.py` son la primera pasada (`r_final.jsonl`). El
  bucle de `copia_podio.py` con la base caída se arregló después de medir. Piden una base molde `tkd_fin_molde` copiada de `tkd`.
