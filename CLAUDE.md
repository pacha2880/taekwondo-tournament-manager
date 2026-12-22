# Reglas del repo

API JSON (FastAPI, `/api/v1`) para organizar torneos de taekwondo. La pantalla es el frontend de Kike, en otro repo: **la API
es el producto y ya la usa otra persona.**

## Dónde vive cada cosa

| Qué | Dónde |
|---|---|
| Qué hace un endpoint | su `description` en el código; se lee en `/docs` |
| Cómo se combinan los endpoints | `docs/API.md` |
| Por qué es así | `docs/DECISIONS.md` |
| Qué falta o está en duda | `docs/BACKLOG.md` |
| Qué cambió para quien usa la API | `CHANGELOG.md`, `[Unreleased]` |
| Correr, probar, desplegar | `README.md` |
| El resultado exacto de cada caso | los tests |

**Cada hecho se escribe una vez, en su lugar y en presente.** Si cambia, se reescribe; la historia es de git. Una regla que
una máquina puede revisar es un test, no un párrafo.

- `app/api/`: un router por recurso. Solo HTTP: ruta, permiso, textos de `/docs` y el `commit`.
- `app/services/`: las reglas. La función que escribe bloquea, revisa, cambia y levanta `HTTPException`; no hace `commit`.
  En `access.py` está lo que usan todas: `404`, visibilidad, bloqueos y estado del torneo.
- `app/models.py`: tablas. `app/schemas/`: entrada y salida, un archivo por recurso.
- `tests/test_*.py` por área; `tests/simulation` juega torneos al azar con semilla; `tests/chaos` busca carreras (Postgres).

## Cambiar

1. **El cambio más chico que resuelve el pedido completo.** Lo que encuentres de paso va a `docs/BACKLOG.md`.
2. **Busca antes de escribir.** Una regla vive en una sola función; a la segunda copia, se extrae.
3. **No inventes reglas del torneo.** Si un caso no está en los tests ni en los documentos, pregunta a Pacha: todas las dudas
   juntas, con opciones y tu recomendación. Una regla nueva empieza por sus casos: 0 y 1 inscrito, pase directo,
   descalificado, retiro, todos descalificados.
4. **Primero el test que falla,** en un bug y en una regla nueva. El nombre del test cuenta la situación y el resultado.
5. **Sin comentarios ni docstrings.** Lo que dirían va en un nombre; el porqué que no cabe, en `docs/DECISIONS.md`.
6. **Textos en español** (`detail` se muestra tal cual); rutas, campos, enums y código en inglés.

## No romper

7. **El contrato.** Lo publicado (rutas, campos, enums, códigos, tags y nombre de la función del endpoint) no se renombra ni se
   quita; lo nuevo se suma. Un cambio incompatible se acuerda con Kike **antes** de llegar a `dev`.
8. **La privacidad: hay menores.** Sin token nunca salen CI, fecha de nacimiento, peso ni estatura. Un endpoint nace
   `ADMIN_ONLY`; abrirlo a un rol o al público es una decisión. Lo ajeno responde `404`.
9. **Los datos.** Una migración solo agrega: columna nula o con `server_default`, tabla, índice. Lo viejo se deja de usar.
10. **La concurrencia.** Quien revisa un estado antes de escribir usa `lock_tournament_or_404` o `lock_and_reread_or_404`: primero
    el torneo, después la fila.

## Trampas

- `tournament.status` se calcula (entra solo en `weigh_in`); se escribe en `stored_status`. Cambia con acciones, nunca con `PATCH`.
- Una llave de exhibición no tiene categoría: usar `bracket.tournament` y `bracket.rounds_to_win`.
- Una categoría puede ser de combate, de poomsae o Festival. `Match` y `RoundScore` son solo de combate.
- Puntos, pesos, edades y grados salen del torneo, nunca de una constante.
- La hora es `clock.utc_now_naive()`; en los tests la mueve el fixture `clock`.

## Probar y entregar

11. **`.venv/bin/pytest -q` entero antes de cada commit.** Postgres y las migraciones los corre el CI.
12. **Una acción nueva de un usuario entra al simulador** con lo que siempre tiene que cumplirse. Una semilla que falló va a
    `tests/simulation/regression_seeds.txt`; una falla del caos, a un test normal.
13. **Rama desde `origin/dev` y PR a `dev`.** Un commit por paso verificado, en español: `feat:`, `fix:`, `refactor:`, `test:`,
    `docs:`, `chore:`; `feat!:` si es incompatible.
14. **Antes de mergear, lee el diff como si fuera de otro:** ¿repite algo?, ¿rompe el contrato?, ¿filtra un dato?, ¿quién más
    usaba lo que cambió (también `scripts/`)?, ¿qué documento quedó mintiendo? Con el CI en verde, se mergea sin pedir permiso.
15. **`main` es producción:** solo Pacha mergea ahí y crea tags. Preparar una versión: skill `release`.
16. **Después del merge,** en Notion: si cambió la API, un aviso en «Avisos para el frontend (Kike)» de la página Taekwondo
    Torneos; siempre, «Progreso» y «Siguiente paso» de su fila en Proyectos.

`confidencial/` y `.env` no se leen.
