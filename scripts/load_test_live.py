"""Prueba de carga local del stream en vivo (`GET /tournaments/{id}/live/stream`). No corre en el CI ni en la suite.

Qué mide: con N clientes SSE conectados, un servidor uvicorn limitado a ~0,1 CPU y un round cargado por segundo,
cuánto tarda cada cambio desde que se pide cargarlo hasta que cada cliente recibe el evento. Objetivo (docs/BACKLOG.md,
0.11.0): p95 < 1 s con 300 clientes.

Cómo: crea una base SQLite temporal con un torneo en curso y un área con una cola de combates, levanta un uvicorn de un
solo proceso contra esa base y lo limita con SIGSTOP/SIGCONT (corre `--cpu` de cada período de 100 ms y se congela el
resto, como la cuota de CPU de Render gratis). Conecta los clientes, carga un round por segundo por la API y anota,
por cada cliente, cuándo llega el evento que trae ese round. Los clientes y el servidor comparten la máquina: el
número es una cota pesimista de lo que vería un cliente real.

Uso, desde la raíz del repo (necesita `httpx`, que ya está instalado):
    .venv/bin/python scripts/load_test_live.py [--clients 300] [--seconds 30] [--cpu 0.1] [--port 8765]
Con `--cpu 0` no se limita el servidor. Imprime p50, p95 y máximo, y sale con código 1 si el p95 pasa de 1 s.
"""

import argparse
import asyncio
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
PERIOD_SECONDS = 0.1
TARGET_P95_SECONDS = 1.0
ADMIN = ("admin", "carga-local-0123456789")
SECRET_KEY = "carga-local-solo-para-la-prueba-0123456789"


def create_data(database_url: str, matches: int) -> list[int]:
    """Torneo en curso, un área y `matches` combates de exhibición pendientes en su cola. Devuelve los ids."""
    os.environ["DATABASE_URL"] = database_url
    sys.path.insert(0, str(ROOT))
    from app.database import Base, SessionLocal, engine
    from app.models import Area, Athlete, Bracket, Club, Gender, Grade, Match, Tournament, TournamentStatus

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        club = Club(name="Club de carga")
        tournament = Tournament(name="Carga", date=date(2027, 5, 10), location="Local", stored_status=TournamentStatus.IN_PROGRESS)
        db.add_all([club, tournament])
        db.flush()
        area = Area(tournament_id=tournament.id, name="Área 1", color="#1E88E5")
        athletes = [
            Athlete(name=f"Atleta {i}", birth_date=date(2010, 1, 1), gender=Gender.MALE, grade=Grade.KUP_5, weight_kg=40, club_id=club.id)
            for i in range(2)
        ]
        db.add_all([area, *athletes])
        db.flush()
        match_ids = []
        for position in range(1, matches + 1):
            bracket = Bracket(tournament_id=tournament.id, name=f"Exhibición {position}", size=2)
            db.add(bracket)
            db.flush()
            match = Match(
                bracket_id=bracket.id, round_number=1, slot=0, athlete_red_id=athletes[0].id,
                athlete_blue_id=athletes[1].id, area_id=area.id, queue_position=position,
            )
            db.add(match)
            db.flush()
            match_ids.append(match.id)
        db.commit()
        return [tournament.id, *match_ids]


def throttle(process: subprocess.Popen, cpu: float, stop: threading.Event) -> None:
    """Deja correr al proceso `cpu` de cada período y lo congela el resto (cuota de CPU de un contenedor)."""
    while not stop.is_set():
        process.send_signal(signal.SIGCONT)
        time.sleep(PERIOD_SECONDS * cpu)
        process.send_signal(signal.SIGSTOP)
        time.sleep(PERIOD_SECONDS * (1 - cpu))
    process.send_signal(signal.SIGCONT)


class Run:
    def __init__(self, clients: int, seconds: int, url: str, tournament_id: int, match_ids: list[int], token: str, server_pid: int):
        self.server_pid = server_pid
        self.server_cpu = 0.0
        self.measured_seconds = 0.0
        self.ready = 0  # clientes que ya recibieron su snapshot
        self.clients, self.seconds, self.url = clients, seconds, url
        self.tournament_id, self.match_ids, self.token = tournament_id, match_ids, token
        self.sent_at: dict[int, float] = {}  # rounds cargados en total -> hora en que se pidió
        self.latencies: list[float] = []
        self.failed = 0

    async def listen(self, http: httpx.AsyncClient) -> None:
        try:
            async with http.stream("GET", f"{self.url}/api/v1/tournaments/{self.tournament_id}/live/stream") as response:
                first = True
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    if first:
                        first = False
                        self.ready += 1
                        continue
                    arrived = time.monotonic()
                    # Cada round cargado agrega un `match_id` (solo lo trae `round_scores`): sirve de número de versión.
                    total = line.count('"match_id"')
                    if total in self.sent_at:
                        self.latencies.append(arrived - self.sent_at[total])
        except httpx.HTTPError:
            self.failed += 1

    async def produce(self, http: httpx.AsyncClient) -> None:
        headers = {"Authorization": f"Bearer {self.token}"}
        for number, match_id in enumerate(self.match_ids[: self.seconds], start=1):
            self.sent_at[number] = time.monotonic()
            resp = await http.post(f"{self.url}/api/v1/matches/{match_id}/rounds", json={"round_number": 1, "red_points": 5, "blue_points": 1}, headers=headers)
            resp.raise_for_status()
            await asyncio.sleep(1)

    async def main(self) -> None:
        limits = httpx.Limits(max_connections=None, max_keepalive_connections=0)
        async with httpx.AsyncClient(limits=limits, timeout=httpx.Timeout(None, connect=30)) as http:
            listeners = [asyncio.create_task(self.listen(http)) for _ in range(self.clients)]
            while self.ready + self.failed < self.clients:  # que todos reciban su snapshot antes del primer round
                await asyncio.sleep(0.5)
            cpu_before, started = server_cpu_seconds(self.server_pid), time.monotonic()
            await self.produce(http)
            self.server_cpu = server_cpu_seconds(self.server_pid) - cpu_before
            self.measured_seconds = time.monotonic() - started
            await asyncio.sleep(2)
            for task in listeners:
                task.cancel()
            await asyncio.gather(*listeners, return_exceptions=True)


def server_cpu_seconds(pid: int) -> float:
    """CPU (usuario + sistema) que lleva consumida el proceso; solo Linux."""
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")


def wait_until_up(url: str) -> None:
    for _ in range(100):
        try:
            if httpx.get(f"{url}/health", timeout=1).status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise SystemExit("el servidor no arrancó")


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * fraction))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--clients", type=int, default=300)
    parser.add_argument("--seconds", type=int, default=30, help="rounds cargados, uno por segundo")
    parser.add_argument("--cpu", type=float, default=0.1, help="fracción de CPU del servidor; 0 = sin límite")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory() as folder:
        database_url = f"sqlite:///{folder}/carga.db"
        tournament_id, *match_ids = create_data(database_url, args.seconds)
        env = {**os.environ, "DATABASE_URL": database_url, "SECRET_KEY": SECRET_KEY, "ADMIN_USERNAME": ADMIN[0], "ADMIN_PASSWORD": ADMIN[1]}
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(args.port), "--log-level", "warning"], cwd=ROOT, env=env
        )
        stop = threading.Event()
        try:
            url = f"http://127.0.0.1:{args.port}"
            wait_until_up(url)
            token = httpx.post(f"{url}/api/v1/auth/login", data={"username": ADMIN[0], "password": ADMIN[1]}).json()["access_token"]
            if args.cpu:
                threading.Thread(target=throttle, args=(server, args.cpu, stop), daemon=True).start()
            run = Run(args.clients, args.seconds, url, tournament_id, match_ids, token, server.pid)
            asyncio.run(run.main())
        finally:
            stop.set()
            time.sleep(PERIOD_SECONDS)
            server.terminate()
            server.wait(timeout=10)

    expected = args.clients * min(args.seconds, len(match_ids))
    if not run.latencies:
        print("Ningún cliente recibió eventos.")
        return 1
    p50, p95 = percentile(run.latencies, 0.5), percentile(run.latencies, 0.95)
    print(f"{args.clients} clientes, {args.seconds} rounds, CPU {args.cpu or 'sin límite'}: {len(run.latencies)}/{expected} entregas, {run.failed} clientes caídos")
    print(f"CPU del servidor durante la medición: {run.server_cpu:.2f} s en {run.measured_seconds:.0f} s ({run.server_cpu / run.measured_seconds:.0%} de un núcleo)")
    print(f"latencia p50 {p50:.3f} s, p95 {p95:.3f} s, máx {max(run.latencies):.3f} s (objetivo p95 < {TARGET_P95_SECONDS} s)")
    return 0 if p95 < TARGET_P95_SECONDS and len(run.latencies) >= 0.95 * expected else 1


if __name__ == "__main__":
    sys.exit(main())
