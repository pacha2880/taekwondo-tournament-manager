import argparse
import asyncio
import collections
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx
from http_medida import ROOT, wait_until_up
from paginas import drawn_and_weighed_paths, limit_cpu

STUCK_AFTER_SECONDS = 12
VARIANTS = {
    "dev tal cual (5+10 conexiones, 40 hilos)": [],
    "40 conexiones": ["--conexiones", "40"],
    "a lo sumo 12 pedidos a la vez": ["--pedidos-a-la-vez", "12"],
}


async def burst(url: str, paths: list[str]) -> tuple[float, dict]:
    async with httpx.AsyncClient(base_url=url, timeout=STUCK_AFTER_SECONDS, limits=httpx.Limits(max_connections=400)) as http:
        started = time.perf_counter()
        responses = await asyncio.gather(*[http.get(path) for path in paths], return_exceptions=True)
        kinds = collections.Counter("atascado" if isinstance(r, Exception) else str(r.status_code) for r in responses)
        return time.perf_counter() - started, dict(kinds)


def trial(port: int, flags: list[str], paths: list[str], warm_up: bool, cpu: float) -> tuple[float, dict]:
    server = subprocess.Popen(
        [sys.executable, "-W", "ignore", str(Path(__file__).with_name("servidor.py")), "--puerto", str(port), *flags],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        url = f"http://127.0.0.1:{port}"
        wait_until_up(url)
        if warm_up:
            for path in ("/api/v1/tournaments", "/api/v1/categories?tournament_id=1", paths[0]):
                httpx.get(url + path, timeout=30)
        if cpu:
            limit_cpu(server.pid, cpu)
        return asyncio.run(burst(url, paths))
    finally:
        server.kill()
        server.wait()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--intentos", type=int, default=4)
    parser.add_argument("--puerto", type=int, default=8940)
    parser.add_argument("--variante", type=int, required=True)
    parser.add_argument("--caliente", action="store_true")
    parser.add_argument("--cpu", type=float, default=0)
    args = parser.parse_args()
    name, flags = list(VARIANTS.items())[args.variante]
    pages = drawn_and_weighed_paths()
    for page, paths in pages.items():
        runs = [trial(args.puerto, flags, paths, args.caliente, args.cpu) for _ in range(args.intentos)]
        row = {"variante": name, "caliente": args.caliente, "cpu": args.cpu or "libre", "pagina": page, "pedidos_juntos": len(paths), "segundos": [round(s, 2) for s, _ in runs], "respuestas": [k for _, k in runs]}
        print(json.dumps(row, ensure_ascii=False), flush=True)
        with (Path(__file__).parent / "resultados" / "estancamiento.jsonl").open("a") as out:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
