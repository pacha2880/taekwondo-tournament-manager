---
paths:
  - "alembic/**"
  - "app/models.py"
---
# Migraciones

Dentro de `0.x`, las migraciones de Alembic **solo agregan**: nunca borrar ni renombrar. Cuentan como aditivas una
columna nueva opcional, una columna `NOT NULL` con `server_default` y un backfill de una columna nueva. Así, volver a
un tag anterior sigue funcionando sobre una base ya migrada. Para quitar o cambiar algo, dejar lo viejo sin usar.

Excepciones:
- `e5c7a3f90b18` (2026-11-26) borró columnas viejas porque se vaciaron todas las bases: desde ahí no se vuelve a un
  tag ≤ 0.8.1 sobre una base migrada.
- `d4b7e2a9c561` (0.10.0) relaja `brackets.category_id` a nulo para las llaves de exhibición, que el código anterior no
  sabe leer. Para volver a un tag ≤ 0.9.0 hay que correr su downgrade, que borra esas llaves.
- `e3f9b1c7a254` (0.14.0) suma el valor `poomsae` a `discipline`, que el código ≤ 0.13.x no sabe leer. Para volver a
  esos tags hay que correr su downgrade, que borra las categorías de poomsae con sus inscripciones.

Las valida el servicio `dev` de Render (corre contra Neon en cada push a `dev`).
