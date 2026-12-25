import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
os.environ.setdefault("CLOSING_EMAILS_WATCHER", "off")
os.environ.setdefault("SECRET_KEY", "medida-local-solo-para-la-prueba-0123456789")

from fastapi.testclient import TestClient  # noqa: E402
from rutas import DATABASE_URL, routes  # noqa: E402
from sqlalchemy import event  # noqa: E402

from app.auth import create_access_token  # noqa: E402
from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import live_board  # noqa: E402

REPEATS = 15
queries: list[float] = []


@event.listens_for(engine, "before_cursor_execute")
def _start(conn, *_):
    conn.info["started"] = time.perf_counter()


@event.listens_for(engine, "after_cursor_execute")
def _stop(conn, *_):
    queries.append(time.perf_counter() - conn.info["started"])


def main() -> None:
    rows = []
    with TestClient(app) as client:
        admin = {"Authorization": f"Bearer {create_access_token('admin')}"}
        for name, path, needs_admin in routes(DATABASE_URL):
            headers = admin if needs_admin else {}
            client.get(path, headers=headers)
            totals, database, counts = [], [], []
            for _ in range(REPEATS):
                queries.clear()
                started = time.perf_counter()
                response = client.get(path, headers=headers)
                totals.append(time.perf_counter() - started)
                database.append(sum(queries))
                counts.append(len(queries))
            assert response.status_code == 200, (path, response.text[:200])
            rows.append({
                "ruta": name, "path": path, "consultas": counts[-1], "bytes": len(response.content),
                "total_ms": round(statistics.median(totals) * 1000, 2), "base_ms": round(statistics.median(database) * 1000, 2),
            })
        live_board._history.clear()
        queries.clear()
        started = time.perf_counter()
        client.get(next(path for name, path, _ in routes(DATABASE_URL) if name.startswith("pantalla")))
        rows.append({"ruta": "pantalla en vivo (reconstruir la foto)", "path": "", "consultas": len(queries), "bytes": 0,
                     "total_ms": round((time.perf_counter() - started) * 1000, 2), "base_ms": round(sum(queries) * 1000, 2)})
    print(f"{'ruta':42}{'consultas':>10}{'total ms':>10}{'base ms':>9}{'KB':>8}")
    for row in rows:
        print(f"{row['ruta']:42}{row['consultas']:>10}{row['total_ms']:>10}{row['base_ms']:>9}{row['bytes'] / 1024:>8.1f}")
    Path(__file__).with_name("resultados").mkdir(exist_ok=True)
    Path(__file__).parent.joinpath("resultados", "consultas.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
