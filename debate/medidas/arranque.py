import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CGROUP = Path("/sys/fs/cgroup/cpu")
IMPORT = "import app.main"
OPENAPI = "from app.main import app; app.openapi()"


def in_quota(share: float, command: list[str]) -> float:
    group = CGROUP / f"arranque-{share or 'libre'}"
    group.mkdir(exist_ok=True)
    (group / "cpu.cfs_period_us").write_text("100000")
    (group / "cpu.cfs_quota_us").write_text(str(int(100_000 * share)) if share else "-1")

    def join() -> None:
        (group / "cgroup.procs").write_text(str(os.getpid()))

    started = time.perf_counter()
    subprocess.run(command, cwd=ROOT, check=True, preexec_fn=join, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return round(time.perf_counter() - started, 2)


def main() -> None:
    alembic = str(Path(sys.executable).with_name("alembic"))
    rows = [
        {
            "cpu": share or "libre",
            "alembic upgrade head (ya migrada)": in_quota(share, [alembic, "upgrade", "head"]),
            "importar app.main": in_quota(share, [sys.executable, "-c", IMPORT]),
        }
        for share in (0, 1, 0.5, 0.1)
    ]
    for row in rows:
        print(row, flush=True)
    (Path(__file__).parent / "resultados" / "arranque.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
