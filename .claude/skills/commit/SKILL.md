---
name: commit
description: Cómo commitear y llegar a dev en este repo — rama propia, un commit por sub-paso, separar por hunks, estilo feat/fix/chore, PR a dev. Usar al cerrar cada sub-paso verificado; no hace falta orden del usuario.
---

# Commit

1. Una rama propia desde `origin/dev` (`<versión>/<bloque>`, `fix/...` o `docs/...`); nunca commitear directo en `dev`
   ni en `main`. A `dev` se llega por PR (skill `fabrica`).
2. Un commit por sub-paso verificado, no uno por fase. Si un archivo mezcla cambios de varios sub-pasos
   (típico: `CHANGELOG.md` o un archivo de tests), separar por hunks para que cada commit lleve solo lo suyo
   (`git apply --cached` con un parche parcial; `git add -p` no funciona acá porque es interactivo).
3. Mensaje `feat:` / `fix:` / `chore:` / `docs:` (`feat!:` si es incompatible), en español. `test:` solo para los
   tests de una tabla de casos, que se commitean en rojo antes de implementar (skill `implementar-bloque`). La línea de
   `CHANGELOG.md` va en el mismo commit que el cambio.
4. Antes de mergear el PR, correr el subagente `revisor` sobre la rama. Los **Bloquea** e **Importante** se arreglan (en la
   conversación principal, no el revisor) y se vuelve a revisar, máximo 3 vueltas; después parar y preguntar al
   usuario. Los **Menor**, si son baratos. Mostrarle al usuario los hallazgos y qué se hizo con cada uno.
5. Push de la rama y `gh pr create --base dev`. El merge (`gh pr merge --merge --delete-branch`) va con el CI en
   verde y sin hallazgos del revisor, salvo un cambio **incompatible** que todavía no se acordó con Kike (paso 7): ahí
   parar y preguntar. Si con el merge se cierra una versión, proponer `/release`; si no, no mencionar tags.
6. Si hace falta apartar cambios para aislar este commit: el stash se comparte entre sesiones y worktrees, así que
   nunca `git stash pop`. Guardar con `git stash push -u -m <tag>`, anotar el sha
   (`git stash list --format='%H %gs'`), y después del commit recuperar con `git stash apply <sha>` y borrar esa
   entrada (`git stash drop`, buscándola por el tag). Si choca (típico en `CHANGELOG.md`), resolver dejando las dos partes y avisar.
7. Después del merge a `dev`, si cambió la API (algo nuevo o incompatible), sumar el aviso en la sección
   «Avisos para el frontend (Kike)» de la página Taekwondo Torneos de Notion: versión, si es incompatible, y qué
   tiene que cambiar el frontend. En la misma pasada, actualizar «Progreso» y «Siguiente paso» de la fila del
   proyecto en Proyectos. Antes del merge no: el aviso describe lo que ya está en el servicio `dev`. Un cambio
   **incompatible** además se acuerda con Kike antes del push (ver `DECISIONS.md`, 2026-11-12: `dev` es un entorno
   compartido con su frontend).
