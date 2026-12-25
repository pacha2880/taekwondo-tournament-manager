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

ROOT = Path('/home/claude/taekwondo-tournament-manager')
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
os.environ.setdefault("SECRET_KEY", "medida-local-solo-para-la-prueba-0123456789")
from rutas import DATABASE_URL, routes  # noqa: E402

from app.auth import create_access_token  # noqa: E402


def cpu_seconds(pid: int) -> float:
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


def wait_until_up(url: str) -> None:
    for _ in range(300):
        try:
            if httpx.get(f"{url}/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise SystemExit("el servidor no arrancó")


async def burst(url: str, path: str, headers: dict, seconds: float, workers: int) -> list[float]:
    latencies: list[float] = []
    async with httpx.AsyncClient(limits=httpx.Limits(max_connections=workers), timeout=120) as http:
        deadline = time.monotonic() + seconds

        async def worker() -> None:
            while time.monotonic() < deadline:
                started = time.perf_counter()
                response = await http.get(url + path, headers=headers)
                assert response.status_code == 200, response.text[:200]
                latencies.append(time.perf_counter() - started)

        await asyncio.gather(*[worker() for _ in range(workers)])
    return latencies


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--puerto", type=int, default=8899)
    parser.add_argument("--segundos", type=float, default=1.5)
    parser.add_argument("--a-la-vez", type=int, default=1)
    parser.add_argument("--nombre", default="http")
    args = parser.parse_args()
    env = {**os.environ, "CLOSING_EMAILS_WATCHER": "off"}
    server = subprocess.Popen(
        [sys.executable, "-W", "ignore", "-m", "uvicorn", "app.main:app", "--port", str(args.puerto), "--log-level", "warning"], cwd=ROOT, env=env
    )
    url = f"http://127.0.0.1:{args.puerto}"
    rows = []
    try:
        wait_until_up(url)
        admin = {"Authorization": f"Bearer {create_access_token('admin')}"}
        print(f"{'ruta':42}{'p50 ms':>9}{'p95 ms':>9}{'req/s':>8}{'CPU ms/req':>12}")
        for name, path, needs_admin in routes(DATABASE_URL):
            headers = admin if needs_admin else {}
            httpx.get(url + path, headers=headers, timeout=60)
            before, started = cpu_seconds(server.pid), time.monotonic()
            latencies = asyncio.run(burst(url, path, headers, args.segundos, args.a_la_vez))
            elapsed, cpu = time.monotonic() - started, cpu_seconds(server.pid) - before
            row = {
                "ruta": name, "p50_ms": round(statistics.median(latencies) * 1000, 1), "p95_ms": round(percentile(latencies, 0.95) * 1000, 1),
                "req_s": round(len(latencies) / elapsed, 1), "cpu_ms_por_req": round(cpu * 1000 / len(latencies), 1),
            }
            rows.append(row)
            print(f"{name:42}{row['p50_ms']:>9}{row['p95_ms']:>9}{row['req_s']:>8}{row['cpu_ms_por_req']:>12}", flush=True)
    finally:
        server.terminate()
        server.wait(timeout=10)
    folder = Path(__file__).parent / "resultados"
    folder.mkdir(exist_ok=True)
    (folder / f"{args.nombre}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
