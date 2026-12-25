import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

import httpx
import sqlalchemy as sa
from http_medida import ROOT, burst, cpu_seconds, percentile, wait_until_up
from paginas import drawn_and_weighed_paths, limit_cpu
from rutas import DATABASE_URL, routes

from app.auth import create_access_token

PROTOTYPES = ROOT / "debate" / "prototipos"


def matches_in_a_fixed_order(value):
    if isinstance(value, dict) and "matches" in value:
        return {**value, "matches": sorted(value["matches"], key=lambda match: match["id"])}
    return value


def matches_of(database_url: str, path: str) -> list[int]:
    with sa.create_engine(database_url).connect() as db:
        query = "select m.id from matches m join brackets b on b.id = m.bracket_id where b.category_id = :c"
        return list(db.scalars(sa.text(query), {"c": int(path.split("/")[2])}))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rust", required=True, help="binario de prototipos/rust")
    parser.add_argument("--segundos", type=float, default=1.5)
    parser.add_argument("--a-la-vez", type=int, default=1)
    parser.add_argument("--cpu", type=float, default=0)
    parser.add_argument("--puerto", type=int, default=8970)
    parser.add_argument("--nota", default="base local")
    parser.add_argument("--comparar", action="store_true")
    args = parser.parse_args()
    env = {**os.environ, "CLOSING_EMAILS_WATCHER": "off"}
    python = subprocess.Popen([sys.executable, "-W", "ignore", str(PROTOTYPES / "python_afinado" / "servidor.py"), str(args.puerto)], env=env)
    rust = subprocess.Popen([args.rust, str(args.puerto + 1)], env=env)
    urls = {"python": (f"http://127.0.0.1:{args.puerto}", python), "rust": (f"http://127.0.0.1:{args.puerto + 1}", rust)}
    direct = os.environ.get("DATABASE_URL_DIRECTA", DATABASE_URL)
    paths = {name: path for name, path, _ in routes(direct)}
    registrations = paths["inscripciones del torneo (admin)"].removeprefix("/api/v1")
    categories = paths["categorías con inscritos"].removeprefix("/api/v1")
    brackets = [path.removeprefix("/api/v1") for path in drawn_and_weighed_paths()["torneo en curso"]]
    eight = next(path for path in brackets if len(matches_of(direct, path)) == 7)
    admin = {"Authorization": f"Bearer {create_access_token('admin')}"}
    try:
        for url, _ in urls.values():
            wait_until_up(url)
        python_url, rust_url = urls["python"][0], urls["rust"][0]
        if args.comparar:
            for path in (registrations, categories, *brackets):
                today = matches_in_a_fixed_order(httpx.get(f"{python_url}/api/v1{path}", headers=admin, timeout=60).json())
                variants = [f"{python_url}/sql{path}", f"{rust_url}/sql{path}"] + ([] if path == categories else [f"{python_url}/orm{path}"])
                for variant in variants:
                    assert matches_in_a_fixed_order(httpx.get(variant, timeout=60).json()) == today, f"{variant} no responde lo mismo"
            print(f"mismo JSON en las variantes: {2 + len(brackets)} rutas")
        if args.cpu:
            for _, process in urls.values():
                limit_cpu(process.pid, args.cpu)
        print(f"{'':52}{'p50 ms':>8}{'p95 ms':>8}{'req/s':>8}{'CPU ms/req':>12}")
        for label, path in (("categorías con inscritos", categories), ("una llave de 8", eight), ("inscripciones del torneo", registrations)):
            for variant, side, prefix in (("hoy", "python", "/api/v1"), ("Python, carga junta", "python", "/orm"), ("Python, SQL a mano", "python", "/sql"), ("Rust", "rust", "/sql")):
                if prefix == "/orm" and path == categories:
                    continue
                url, process = urls[side]
                httpx.get(url + prefix + path, headers=admin, timeout=120)
                before = cpu_seconds(process.pid)
                times = asyncio.run(burst(url, prefix + path, admin, args.segundos, args.a_la_vez))
                cpu = (cpu_seconds(process.pid) - before) * 1000 / len(times)
                row = {"nota": args.nota, "cpu": args.cpu or "libre", "a_la_vez": args.a_la_vez, "ruta": label, "variante": variant,
                       "p50_ms": round(statistics.median(times) * 1000, 2), "p95_ms": round(percentile(times, 0.95) * 1000, 2),
                       "req_s": round(len(times) / args.segundos, 1), "cpu_ms_por_req": round(cpu, 2)}
                print(f"{label + ' · ' + variant:52}{row['p50_ms']:>8}{row['p95_ms']:>8}{row['req_s']:>8}{row['cpu_ms_por_req']:>12}", flush=True)
                with (Path(__file__).parent / "resultados" / "lenguajes.jsonl").open("a") as out:
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
    finally:
        for _, process in urls.values():
            process.kill()


if __name__ == "__main__":
    main()
