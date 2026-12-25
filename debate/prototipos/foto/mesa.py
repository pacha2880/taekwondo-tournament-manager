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

VARIANTS = {
    "nadie": {"flags": ["--pedidos-a-la-vez", "12"], "page": None},
    "limite12": {"flags": ["--pedidos-a-la-vez", "12"], "page": "llaves"},
    "limite3+fila": {"flags": ["--pedidos-a-la-vez", "3", "--fila-aparte-para-la-mesa"], "page": "llaves"},
    "resumen sql": {"flags": ["--pedidos-a-la-vez", "12", "--con-resumen"], "page": "resumen"},
    "foto, Kike igual": {"flags": ["--foto"], "page": "llaves"},
    "foto, un pedido": {"flags": ["--foto"], "page": "foto"},
}


def fresh_copy(copy: str) -> None:
    with sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT").connect() as db:
        db.execute(sa.text(f"drop database if exists {copy} with (force)"))
        db.execute(sa.text(f"create database {copy} template tkd owner taekwondo"))


etags = {}


async def page(http: httpx.AsyncClient, tournament_url: str, tournament_id: int, kind: str) -> None:
    if kind == "foto":
        path = f"/api/v1/tournaments/{tournament_id}/publication/summary"
        a = await http.get(path, headers={"If-None-Match": etags.get(id(http), "")})
        assert a.status_code in (200, 304), a.status_code
        etags[id(http)] = a.headers["etag"]
        return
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


async def load_rounds(url, token, matches, pause, delay):
    times, reads, failures = [], [], []
    await asyncio.sleep(delay)
    async with httpx.AsyncClient(base_url=url, timeout=120, headers={"Authorization": f"Bearer {token}"}, limits=httpx.Limits(keepalive_expiry=2)) as http:
        for match_id, category_id in matches:
            for round_number in (1, 2):
                started = time.perf_counter()
                answer = await http.post(f"/api/v1/matches/{match_id}/rounds", json={"round_number": round_number, "red_points": 9, "blue_points": 3})
                saved = time.perf_counter()
                times.append(saved - started)
                if answer.status_code != 201:
                    failures.append(answer.status_code)
                seen = await http.get(f"/api/v1/categories/{category_id}/bracket")
                reads.append(time.perf_counter() - saved)
                [match] = [m for m in seen.json()["matches"] if m["id"] == match_id]
                if len(match["round_scores"]) != round_number:
                    failures.append("lectura vieja")
                await asyncio.sleep(max(0, pause - (time.perf_counter() - started)))
    return times, reads, failures


def p(values, q):
    values = sorted(values)
    return round(values[min(len(values) - 1, int(len(values) * q))] * 1000)


async def run(url, kind, tournament_id, token, matches, desks, viewers, pause):
    pages: list[float] = []
    public = []
    for i in range(viewers if kind else 0):
        public.append(asyncio.create_task(refresh_forever(url, f"/api/v1/tournaments/{tournament_id}", tournament_id, kind, pages)))
        await asyncio.sleep(SECONDS_BETWEEN_PAGES / viewers)
    await asyncio.sleep(1)
    results = await asyncio.gather(*[load_rounds(url, token, matches[i::desks], pause, i * pause / desks) for i in range(desks)])
    for t in public:
        assert not t.done(), t.exception()
        t.cancel()
    times, reads, failures = ([x for r in results for x in r[k]] for k in range(3))
    return {"rounds": len(times), "fallos": failures, "guardar_p50": p(times, .5), "guardar_p95": p(times, .95), "guardar_max": p(times, 1),
            "leer_p50": p(reads, .5), "leer_p95": p(reads, .95), "pagina_p50": p(pages, .5) if pages else None, "pagina_p95": p(pages, .95) if pages else None, "paginas": len(pages)}


def measure(name, cpu, desks, viewers, pause, port, database_port) -> dict:
    from app.auth import create_access_token
    variant = VARIANTS[name]
    copy = f"tkd_a_{port}"
    fresh_copy(copy)
    database_url = f"postgresql+psycopg://taekwondo:taekwondo@localhost:{database_port}/{copy}"
    direct = DATABASE_URL.rsplit("/", 1)[0] + f"/{copy}"
    engine = sa.create_engine(direct)
    with engine.connect() as db:
        tournament_id = db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
        matches = [tuple(r) for r in db.execute(sa.text(
            "select m.id, b.category_id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' "
            "and b.category_id is not null and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id"
        ), {"t": tournament_id})]
    engine.dispose()
    environment = {**os.environ, "DATABASE_URL": database_url, "CLOSING_EMAILS_WATCHER": "off"}
    servers = [subprocess.Popen([sys.executable, "-W", "ignore", str(Path(__file__).with_name("servidor.py")), "--puerto", str(port), *variant["flags"]], cwd=ROOT, env=environment, preexec_fn=None)]
    python_url = page_url = f"http://127.0.0.1:{port}"
    try:
        wait_until_up(python_url)
        if variant.get("rust"):
            servers.append(subprocess.Popen([RUST_SERVER, str(port + 1)], env={**environment, "DATABASE_URL": database_url.replace("+psycopg", "")}))
            page_url = f"http://127.0.0.1:{port + 1}"
            time.sleep(1)
        httpx.get(f"{python_url}/api/v1/tournaments", timeout=60)
        for server in servers:
            limit_cpu(server.pid, cpu, servers[0].pid)
        before = sum(cpu_seconds(s.pid) for s in servers)
        started = time.perf_counter()
        result = asyncio.run(run(python_url, variant["page"], tournament_id, create_access_token("admin"), matches[:48], desks, viewers, pause))
        elapsed = time.perf_counter() - started
        extra = httpx.get(python_url + "/stats").json() if "--foto" in variant["flags"] else None
        extra = extra and {"fotos": extra["fotos"], "foto_ms_p50": statistics.median(x[1] for x in extra["ms"][1:] or [[0, 0]])}
        return {"variante": name, "cpu": cpu, "mesas": desks, "publico": viewers, **result, "extra": extra, "cpu_usada_del_limite": round((sum(cpu_seconds(s.pid) for s in servers) - before) / elapsed / cpu, 2)}
    finally:
        for server in servers:
            server.kill()
            server.wait()


def main():
    q = argparse.ArgumentParser()
    q.add_argument("--cpu", type=float, default=0.5); q.add_argument("--mesas", type=int, default=1); q.add_argument("--publico", type=int, default=1)
    q.add_argument("--pausa", type=float, default=0.4); q.add_argument("--rep", type=int, default=1); q.add_argument("--puerto", type=int, default=9120)
    q.add_argument("--base", type=int, default=6001); q.add_argument("--solo", nargs="*", default=[])
    a = q.parse_args()
    for _ in range(a.rep):
        for name in VARIANTS:
            if a.solo and name not in a.solo:
                continue
            r = {"base": a.base, **measure(name, a.cpu, a.mesas, a.publico, a.pausa, a.puerto, a.base)}
            print(json.dumps(r, ensure_ascii=False), flush=True)
            open("/tmp/a-2/resultados.jsonl", "a").write(json.dumps(r, ensure_ascii=False) + "\n")


main()
