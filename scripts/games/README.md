# Grabador de torneos

Graba lo que hace esta API para comparar con ella la que se escribe en
https://github.com/pacha2880/taekwondo-torneos-cloudflare. Usa una base en memoria: no toca ninguna otra.

| Para qué | Comando |
|---|---|
| Grabar los torneos 0 a 999 | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 1000` |
| Grabar 60 torneos que usan el login y el equipo | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind team` |
| Grabar 60 torneos que usan el torneo, su estructura y sus categorías | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind structure` |
| Grabar 60 torneos que usan los clubes y los atletas | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind people` |
| Grabar 60 torneos que usan la inscripción y el pesaje | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind registration` |
| Grabar 60 torneos que usan las áreas y sus colas | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind area` |
| Grabar 60 torneos que usan el llamado y la pantalla en vivo | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind live` |
| Grabar 60 torneos que usan las correcciones y las llaves de exhibición | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind exhibition` |
| Grabar 60 torneos que usan los puntajes de poomsae y la premiación | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind award` |
| Grabar 60 torneos que usan el cierre y los correos | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind closing` |
| Grabar 60 torneos que usan las cuentas de las familias | `PYTHONPATH=. .venv/bin/python scripts/games/record_games.py CARPETA 0 60 --kind account` |
| Correr los casos del repo nuevo contra esta API | `PYTHONPATH=. .venv/bin/python scripts/games/check_cases.py casos.json` |
| Ver las tablas como SQLite estricto | `PYTHONPATH=. .venv/bin/python scripts/games/print_sqlite_schema.py` |

`casos.json` sale del repo nuevo:

```bash
node -e 'import("./cases/index.ts").then(({ cases }) => console.log(JSON.stringify(cases)))' > casos.json
```

El mismo número de torneo, de la misma clase, graba siempre lo mismo. Para comparar otro grupo de operaciones se agrega una
clase como `TeamGameRecorder` y su nombre en `KINDS_OF_GAME`; no se cambia lo que juega `GameRecorder`, porque cambiaría los
torneos ya grabados.

- Una contraseña guardada se graba `clave:<contraseña>`, porque cada API la guarda a su manera. `check_cases.py` la cambia por
  un argon2 de verdad.
- El token del login se graba abierto: lo que dice, y cuánto dura.
- Un caso puede no coincidir a propósito, si Pacha decidió que la API nueva sea distinta. En `rules/` del repo nuevo lleva ★.
- `live_streams.py` lee el stream de la pantalla en vivo sin esperar de verdad: `check_cases.py` adelanta el reloj. En una partida, `events`
  es lo que recibiría tras ese paso quien lo tiene abierto.
- `closing_emails_lap.py` da una vuelta del vigilante de correos de cierre contra un Brevo inventado, sin red. En una partida, un paso con `wake`
  es una vuelta: qué contesta Brevo a cada correo y qué se le mandó.
- `google_stand_in.py` hace de Google: firma los tokens de las familias con claves inventadas al momento y las sirve como Google. En una
  partida, `id_token` es lo que cambia del token de `family:<nombre>`.
- La grabación corre en SQLite. En Postgres `lower` también cambia las letras con tilde, así que los nombres grabados no
  chocan solo por eso.
