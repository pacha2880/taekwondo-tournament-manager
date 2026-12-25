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
