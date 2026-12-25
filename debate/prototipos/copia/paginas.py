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
from rutas import DATABASE_URL

CGROUP = Path("/sys/fs/cgroup/cpu")
PERIOD_MICROSECONDS = 100_000
SAMPLES = 5


def limit_cpu(pid: int, share: float, group_of: int | None = None) -> None:
    group = CGROUP / f"medida-{group_of or pid}-{share}"
    group.mkdir(exist_ok=True)
    (group / "cpu.cfs_period_us").write_text(str(PERIOD_MICROSECONDS))
    (group / "cpu.cfs_quota_us").write_text(str(int(PERIOD_MICROSECONDS * share)))
    for task in Path(f"/proc/{pid}/task").iterdir():
        (group / "tasks").write_text(task.name)


def drawn_and_weighed_paths() -> dict[str, list[str]]:
    with sa.create_engine(os.environ.get("DATABASE_URL_DIRECTA", DATABASE_URL)).connect() as db:
        drawn = db.scalars(sa.text(
            "select category_id from brackets where tournament_id=(select max(id) from tournaments where status='IN_PROGRESS') and category_id is not null"
        )).all()
        weighed = db.scalars(sa.text(
            "select distinct category_id from registrations r join categories c on c.id=r.category_id "
            "where c.tournament_id=(select max(id) from tournaments where name='Copa en pesaje')"
        )).all()
    return {
        "torneo en curso": [f"/api/v1/categories/{c}/bracket" for c in drawn],
        "torneo en pesaje": [f"/api/v1/categories/{c}/registrants" for c in weighed],
    }


async def public_tournament_page(http: httpx.AsyncClient, tournament_id: int) -> int:
    await http.get(f"/api/v1/tournaments/{tournament_id}")
    categories = (await http.get(f"/api/v1/categories?tournament_id={tournament_id}&has_registrants=true")).json()
    drawn = [c["id"] for c in categories if c["has_bracket"]]
    responses = await asyncio.gather(*[http.get(f"/api/v1/categories/{c}/bracket") for c in drawn])
    assert all(r.status_code == 200 for r in responses)
    await http.get(f"/api/v1/tournaments/{tournament_id}/exhibition-brackets")
    return 3 + len(drawn)


async def public_weigh_in_page(http: httpx.AsyncClient, tournament_id: int) -> int:
    await http.get(f"/api/v1/tournaments/{tournament_id}")
    categories = (await http.get(f"/api/v1/categories?tournament_id={tournament_id}&has_registrants=true")).json()
    responses = await asyncio.gather(*[http.get(f"/api/v1/categories/{c['id']}/registrants") for c in categories])
    assert all(r.status_code == 200 for r in responses)
    return 2 + len(categories)


async def public_bracket_page(http: httpx.AsyncClient, category_id: int) -> int:
    responses = await asyncio.gather(*[http.get(f"/api/v1/categories/{category_id}{part}") for part in ("", "/bracket", "/registrants")])
    tournament_id = responses[0].json()["tournament_id"]
    await http.get(f"/api/v1/tournaments/{tournament_id}")
    await http.get(f"/api/v1/tournaments/{tournament_id}/podiums")
    return 5


async def measure(url: str, page, target: int, pid: int) -> dict:
    async with httpx.AsyncClient(base_url=url, timeout=300, limits=httpx.Limits(max_connections=200, keepalive_expiry=2)) as http:
        await page(http, target)
        times, cpu_before = [], cpu_seconds(pid)
        for _ in range(SAMPLES):
            started = time.perf_counter()
            requests = await page(http, target)
            times.append(time.perf_counter() - started)
        return {"pedidos": requests, "mediana_s": round(statistics.median(times), 2), "max_s": round(max(times), 2),
                "cpu_s_por_carga": round((cpu_seconds(pid) - cpu_before) / SAMPLES, 3)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--puerto", type=int, default=8901)
    parser.add_argument("--cpu", type=float, default=0, help="fracción de un núcleo; 0 = sin límite")
    parser.add_argument("--nota", default="base local")
    parser.add_argument("--pedidos-a-la-vez", type=int, default=12)
    parser.add_argument("--solo", default="")
    args = parser.parse_args()
    direct_url = os.environ.get("DATABASE_URL_DIRECTA", DATABASE_URL)
    with sa.create_engine(direct_url).connect() as db:
        current = db.scalar(sa.text("select id from tournaments where status='IN_PROGRESS' order by id desc limit 1"))
        weighing = db.scalar(sa.text("select id from tournaments where name='Copa en pesaje' order by id desc limit 1"))
        biggest = db.scalar(sa.text("select category_id from brackets where tournament_id=:t order by size desc, id limit 1"), {"t": current})
    server = subprocess.Popen(
        [sys.executable, "-W", "ignore", str(Path(__file__).with_name("servidor.py")), "--puerto", str(args.puerto), "--pedidos-a-la-vez", str(args.pedidos_a_la_vez)],
        cwd=ROOT, env={**os.environ, "CLOSING_EMAILS_WATCHER": "off"},
    )
    url = f"http://127.0.0.1:{args.puerto}"
    results = {}
    try:
        wait_until_up(url)
        httpx.get(f"{url}/api/v1/tournaments", timeout=60)
        if args.cpu:
            limit_cpu(server.pid, args.cpu)
        for name, page, target in (
            ("torneo en curso", public_tournament_page, current),
            ("torneo en pesaje", public_weigh_in_page, weighing),
            ("una llave", public_bracket_page, biggest),
        ):
            if not name.startswith(args.solo):
                continue
            results[name] = asyncio.run(measure(url, page, target, server.pid))
            print(f"cpu={args.cpu or 'libre'} {args.nota} | {name}: {results[name]}", flush=True)
    finally:
        server.kill()
        server.wait()
    path = Path(__file__).parent / "resultados" / "paginas.jsonl"
    with path.open("a") as out:
        out.write(json.dumps({"cpu": args.cpu or "libre", "nota": args.nota, **results}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
