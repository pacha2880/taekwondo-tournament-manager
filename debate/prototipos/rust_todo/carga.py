import os, subprocess, sys, time
sys.path[:0] = ["/home/claude/taekwondo-tournament-manager/debate/medidas"]
from paginas import limit_cpu
import httpx, sqlalchemy as sa
T = sa.create_engine("postgresql+psycopg://taekwondo:taekwondo@localhost:5433/tkd").connect().scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
env = {**os.environ, "DATABASE_URL": "postgresql://taekwondo:taekwondo@localhost:6001/tkd"}
p = subprocess.Popen(["/home/claude/work/target/release/torneos-rust", "9370"], env=env)
def cpu(): f = open(f"/proc/{p.pid}/stat").read().split(); return (int(f[13]) + int(f[14])) / os.sysconf("SC_CLK_TCK")
try:
    time.sleep(1); limit_cpu(p.pid, .5)
    for turn in (1, 2):
        for rate in map(int, sys.argv[1:]):
            c, s = cpu(), time.time()
            out = subprocess.run(["/opt/node22/bin/node", "/tmp/b-3/publico.mjs", "http://127.0.0.1:9370", "rust", str(rate), "10", str(T)], capture_output=True, text=True, timeout=60)
            print(rate, "páginas/s", out.stdout.split("\n")[-2] if out.returncode == 0 else out.stderr[-300:], f"CPU del límite {200*(cpu()-c)/(time.time()-s):.0f} %", flush=True)
finally: p.kill(); p.wait()
