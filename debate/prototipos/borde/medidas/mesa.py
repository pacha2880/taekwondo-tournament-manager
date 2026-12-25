import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

import httpx
import sqlalchemy as sa
from http_medida import ROOT, cpu_seconds, wait_until_up
from paginas import limit_cpu
from rutas import DATABASE_URL

sys.path.insert(0, str(ROOT))

ADMIN_URL = os.environ.get("ADMIN_URL", "postgresql+psycopg://postgres@localhost:5433/postgres")
RUST_SERVER = os.environ.get("RUST_SERVER", "/home/claude/work/target/release/torneos-rust")
SECONDS_BETWEEN_PAGES = 2
SECONDS_BETWEEN_ROUNDS = 0.4

B = ["--pedidos-a-la-vez", "12"]
VARIANTS = {
    "nadie": {"flags": B, "page": None},
    "directo": {"flags": B, "page": "llaves"},
    "borde 2 s": {"flags": B, "page": "llaves", "borde": "ttl"},
    "borde con aviso": {"flags": [*B, "--avisar", "http://127.0.0.1:9192"], "page": "llaves", "borde": "aviso"},
    "resumen en Python": {"flags": [*B, "--con-resumen"], "page": "resumen"},
}


def start_edge(mode):
    import shutil
    shutil.rmtree("/tmp/c-2/estado", ignore_errors=True)
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()} | {"WRANGLER_SEND_METRICS": "false", "CI": "1"}
    process = subprocess.Popen(["/home/claude/work/wpy/node_modules/.bin/wrangler", "dev", "--port", "9192", "--inspector-port", "9193", "--ip", "127.0.0.1", "--persist-to", "/tmp/c-2/estado", "--var", f"MODO:{mode}", "--show-interactive-dev-session=false"],
        cwd="/tmp/c-2/borde", env=env, stdout=open("/tmp/c-2/wrangler.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    for _ in range(300):
        try:
            if httpx.get("http://127.0.0.1:9192/nada", timeout=1).status_code == 404:
                return process
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise SystemExit("el borde no arrancó")


def stop_edge(process):
    import signal
    os.killpg(process.pid, signal.SIGTERM)
    process.wait()


def fresh_copy(copy: str) -> None:
    with sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT").connect() as db:
        db.execute(sa.text(f"drop database if exists {copy} with (force)"))
        db.execute(sa.text(f"create database {copy} template tkd owner taekwondo"))


async def page(http: httpx.AsyncClient, tournament_url: str, tournament_id: int, kind: str) -> None:
    await http.get(tournament_url)
    prefix = "/sql" if kind == "sql" else "/api/v1"
    listed = await http.get(f"{prefix}/categories?tournament_id={tournament_id}&has_registrants=true")
    if kind == "resumen":
        paths = [f"/sql/tournaments/{tournament_id}/summary"]
    else:
        paths = [f"{prefix}/categories/{c['id']}/bracket" for c in listed.json() if c["has_bracket"]]
    answers = await asyncio.gather(*[http.get(path) for path in paths])
    assert all(a.status_code == 200 for a in answers), [a.status_code for a in answers]


async def refresh_forever(url: str, tournament_url: str, tournament_id: int, kind: str, durations: list[float]) -> None:
    async with httpx.AsyncClient(base_url=url, timeout=120, limits=httpx.Limits(max_connections=200, keepalive_expiry=2)) as http:
        while True:
            started = time.perf_counter()
            await page(http, tournament_url, tournament_id, kind)
            durations.append(time.perf_counter() - started)
            await asyncio.sleep(max(0, SECONDS_BETWEEN_PAGES - durations[-1]))


async def load_rounds(url: str, token: str, matches: list[int], amount: int) -> tuple[list[float], list[int]]:
    times, failures = [], []
    async with httpx.AsyncClient(base_url=url, timeout=120, headers={"Authorization": f"Bearer {token}"}, limits=httpx.Limits(keepalive_expiry=2)) as http:
        for number in range(amount):
            match_id, round_number = matches[number // 2], number % 2 + 1
            started = time.perf_counter()
            answer = await http.post(f"/api/v1/matches/{match_id}/rounds", json={"round_number": round_number, "red_points": 9, "blue_points": 3})
            times.append(time.perf_counter() - started)
            if answer.status_code != 201:
                failures.append(answer.status_code)
            await asyncio.sleep(SECONDS_BETWEEN_ROUNDS)
    return times, failures


async def run(python_url: str, page_url: str, kind: str | None, tournament_id: int, token: str, matches: list[int], amount: int) -> dict:
    pages: list[float] = []
    public = asyncio.create_task(refresh_forever(page_url, f"{page_url}/api/v1/tournaments/{tournament_id}", tournament_id, kind, pages)) if kind else None
    await asyncio.sleep(1 if public else 0)
    times, failures = await load_rounds(python_url, token, matches, amount)
    if public:
        assert not public.done(), public.exception()
        public.cancel()
    ordered = sorted(times)
    return {
        "rounds": len(times), "fallos": failures, "p50_ms": round(statistics.median(times) * 1000), "p95_ms": round(ordered[int(len(ordered) * 0.95)] * 1000),
        "max_ms": round(ordered[-1] * 1000), "pagina_p50_s": round(statistics.median(pages), 2) if pages else None, "paginas": len(pages),
    }


def measure(name: str, cpu: float, amount: int, port: int, database_port: int) -> dict:
    from app.auth import create_access_token
    variant = VARIANTS[name]
    copy = f"tkd_escritura_{port}"
    fresh_copy(copy)
    database_url = f"postgresql+psycopg://taekwondo:taekwondo@localhost:{database_port}/{copy}"
    direct = DATABASE_URL.rsplit("/", 1)[0] + f"/{copy}"
    engine = sa.create_engine(direct)
    with engine.connect() as db:
        tournament_id = db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
        matches = list(db.scalars(sa.text(
            "select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' "
            "and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id"
        ), {"t": tournament_id}))
    engine.dispose()
    environment = {**os.environ, "DATABASE_URL": database_url, "CLOSING_EMAILS_WATCHER": "off"}
    edge = None
    servers = [subprocess.Popen([sys.executable, "-W", "ignore", str(Path(__file__).with_name("servidor.py")), "--puerto", str(port), *variant["flags"]], cwd=ROOT, env=environment)]
    python_url = page_url = f"http://127.0.0.1:{port}"
    try:
        wait_until_up(python_url)
        if variant.get("borde"):
            edge = start_edge(variant["borde"])
            page_url = "http://127.0.0.1:9192"
        if variant.get("rust"):
            servers.append(subprocess.Popen([RUST_SERVER, str(port + 1)], env={**environment, "DATABASE_URL": database_url.replace("+psycopg", "")}))
            page_url = f"http://127.0.0.1:{port + 1}"
            time.sleep(1)
        httpx.get(f"{python_url}/api/v1/tournaments", timeout=60)
        for server in servers:
            limit_cpu(server.pid, cpu, servers[0].pid)
        count_before = int(httpx.get(f"{python_url}/_cuenta").text)
        before = sum(cpu_seconds(s.pid) for s in servers)
        started = time.perf_counter()
        result = asyncio.run(run(python_url, page_url, variant["page"], tournament_id, create_access_token("admin"), matches, min(amount, 2 * len(matches))))
        elapsed = time.perf_counter() - started
        gets = int(httpx.get(f"{python_url}/_cuenta", timeout=60).text) - count_before
        return {"variante": name, "lecturas_que_llegan_a_python": gets, "cpu": cpu, **result, "cpu_usada_del_limite": round((sum(cpu_seconds(s.pid) for s in servers) - before) / elapsed / cpu, 2)}
    finally:
        if edge:
            stop_edge(edge)
        for server in servers:
            server.kill()
            server.wait()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", type=float, default=0.5)
    parser.add_argument("--rounds", type=int, default=120)
    parser.add_argument("--repeticiones", type=int, default=3)
    parser.add_argument("--puerto", type=int, default=9190)
    parser.add_argument("--puerto-de-la-base", type=int, default=5433)
    parser.add_argument("--solo", default="")
    args = parser.parse_args()
    with (Path("/tmp/c-2/mesa.jsonl")).open("a") as out:
        for _ in range(args.repeticiones):
            for name in VARIANTS:
                if args.solo and name != args.solo:
                    continue
                result = {"puerto_de_la_base": args.puerto_de_la_base, **measure(name, args.cpu, args.rounds, args.puerto, args.puerto_de_la_base)}
                print(result, flush=True)
                out.write(json.dumps(result, ensure_ascii=False) + "\n")
                out.flush()


if __name__ == "__main__":
    main()
