---
name: release
description: Prepara una versión nueva en dev (número, CHANGELOG y PR a main) y deja a Pacha los pasos del merge y el tag. Usar cuando pida liberar, cerrar o sacar una versión.
---

# Publicar una versión

El merge a `main` es el deploy a producción: lo hace Pacha, igual que el tag. Esto lo deja listo.

1. **Comparar** `git log --oneline origin/main..origin/dev` con `[Unreleased]` de `CHANGELOG.md`. Todo lo visible tiene que estar;
   si está vacío, no hay versión.
2. **Proponer el número y esperar su sí.** En `0.x`: minor si hay algo nuevo o incompatible; patch si son solo arreglos.
3. **Leer los documentos contra el código** si es un minor: qué dice algo que ya no es cierto. Se corrige en un PR aparte.
4. **Un commit** `chore: versión X.Y.Z` en una rama, con PR a `dev`:
   - `app/version.py`;
   - `CHANGELOG.md`: `[Unreleased]` pasa a `[X.Y.Z] - AAAA-MM-DD`, arriba queda uno vacío, y se suman los enlaces del final.
     Las versiones publicadas anteriores a la última se quitan: están en su tag.
5. **Correr el caos largo** contra Postgres (README, «Probar») y abrir el PR `dev` → `main`.
6. **Dejarle los pasos:** mergear con merge commit y el CI en verde; ver la versión nueva en `/health`; y después

   ```bash
   git switch main && git pull && git tag -a vX.Y.Z -m "X.Y.Z" && git push origin vX.Y.Z
   ```

Un tag publicado no se mueve ni se borra: si salió mal, sale un patch.
