# Grabador de torneos

Graba lo que hace esta API para comparar con ella la que se escribe en
https://github.com/pacha2880/taekwondo-torneos-cloudflare. Usa una base en memoria: no toca ninguna otra.

| Para qué | Comando |
|---|---|
| Grabar los torneos 0 a 999 | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 1000` |
| Correr los casos del repo nuevo contra esta API | `PYTHONPATH=. .venv/bin/python scripts/games/check_cases.py casos.json` |
| Ver las tablas como SQLite estricto | `PYTHONPATH=. .venv/bin/python scripts/games/print_sqlite_schema.py` |

`casos.json` sale del repo nuevo:

```bash
node -e 'import("./cases/index.ts").then(({ cases }) => console.log(JSON.stringify(cases)))' > casos.json
```

El mismo número de torneo graba siempre lo mismo. Hoy cubre las siete operaciones del piloto; para comparar otra, se
agrega a `GameRecorder.play`.
