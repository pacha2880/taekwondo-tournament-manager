import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import sqlalchemy as sa
from http_medida import ROOT, cpu_seconds, wait_until_up
from mesa import fresh_copy
from paginas import limit_cpu
from rutas import DATABASE_URL

sys.path.insert(0, str(ROOT))


def main() -> None:
    from app.auth import create_access_token
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", type=float, default=0.5)
    parser.add_argument("--puerto", type=int, default=8961)
    parser.add_argument("--puerto-de-la-base", type=int, default=5433)
    args = parser.parse_args()
    copy = f"tkd_inicio_{args.puerto}"
    fresh_copy(copy)
    engine = sa.create_engine(DATABASE_URL.rsplit("/", 1)[0] + f"/{copy}")
    with engine.connect() as db:
        tournament_id = db.scalar(sa.text("select id from tournaments where name='Copa en pesaje' order by id desc limit 1"))
    engine.dispose()
    environment = {**os.environ, "DATABASE_URL": f"postgresql+psycopg://taekwondo:taekwondo@localhost:{args.puerto_de_la_base}/{copy}"}
    server = subprocess.Popen([sys.executable, "-W", "ignore", str(Path(__file__).with_name("servidor.py")), "--puerto", str(args.puerto)], cwd=ROOT, env=environment)
    try:
        url = f"http://127.0.0.1:{args.puerto}"
        wait_until_up(url)
        httpx.get(f"{url}/api/v1/tournaments", timeout=60)
        limit_cpu(server.pid, args.cpu)
        before, started = cpu_seconds(server.pid), time.perf_counter()
        answer = httpx.post(f"{url}/api/v1/tournaments/{tournament_id}/start", headers={"Authorization": f"Bearer {create_access_token('admin')}"}, timeout=300)
        result = {"cpu": args.cpu, "puerto_de_la_base": args.puerto_de_la_base, "estado": answer.status_code,
                  "segundos": round(time.perf_counter() - started, 2), "cpu_s": round(cpu_seconds(server.pid) - before, 2)}
    finally:
        server.kill()
        server.wait()
    print(result)
    with (Path(__file__).parent / "resultados" / "iniciar.jsonl").open("a") as out:
        out.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()
