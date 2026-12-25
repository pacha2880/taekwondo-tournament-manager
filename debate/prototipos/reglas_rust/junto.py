import asyncio, json, os, statistics, subprocess, sys, time
sys.argv = ["x"]; src = open("/tmp/b-2/dos.py").read().split("fresh(); s = servers()")[0]; exec(src)
import httpx
sys.path[:0] = [APP + "/debate/medidas"]
from paginas import limit_cpu
from http_medida import cpu_seconds
def boot(kind, port, db_port, db, cpu=None):
    env = {**os.environ, "CLOSING_EMAILS_WATCHER": "off", "PYTHONDONTWRITEBYTECODE": "1", "DATABASE_URL": f"postgresql+psycopg://taekwondo:taekwondo@localhost:{db_port}/{db}"}
    cmd = [sys.executable, "-W", "ignore", "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "error"] if kind == "py" else ["/tmp/b-2/target/release/servidor", str(port)]
    t = time.perf_counter()
    if cpu:
        g = f"/sys/fs/cgroup/cpu/medida-b2-{cpu}"; os.makedirs(g, exist_ok=True)
        open(g + "/cpu.cfs_period_us", "w").write("100000"); open(g + "/cpu.cfs_quota_us", "w").write(str(int(100000 * cpu)))
        pre = lambda: open(g + "/tasks", "w").write(str(os.getpid()))
    p = subprocess.Popen(cmd, cwd=APP, env=env, preexec_fn=pre if cpu else None)
    while True:
        try: httpx.get(f"http://127.0.0.1:{port}/health", timeout=5); break
        except httpx.HTTPError: time.sleep(.01)
    return p, time.perf_counter() - t
def rss(p): return int(next(l for l in open(f"/proc/{p.pid}/status") if l.startswith("VmRSS")).split()[1]) // 1024
def stop(p): p.kill(); p.wait()
Q = "select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=(select max(id) from tournaments where status='IN_PROGRESS') and m.status='PENDING' and athlete_red_id is not null and athlete_blue_id is not null and not exists(select 1 from round_scores r where r.match_id=m.id) order by 1"
def ready(e):
    with e.connect() as c: return list(c.scalars(sa.text(Q)))
fresh()
print("ARRANQUE (proceso a primer /health)")
for cpu in (0.5, 0.1):
    for kind in ("py", "ru"):
        ts = []
        for _ in range(2 if kind == "py" else 3): p, t = boot(kind, 9152, 5433, "tkd_b2", cpu); ts.append(round(t, 2)); stop(p)
        print(" ", kind, "cpu", cpu, ts)
print("GUARDAR UN ROUND, 0,5 CPU, base a 2,4 ms")
for rep in range(2):
    for kind, db, e in (("py", "tkd_b", dbs[0]), ("ru", "tkd_b2", dbs[1])):
        ids = ready(e)[:20]; e.dispose(); p, _ = boot(kind, 9153, 6001, db, 0.5); c = httpx.Client(base_url="http://127.0.0.1:9153", headers=MESA, timeout=30); c.get("/health")
        c.post(f"/api/v1/matches/{ids[0]}/rounds", json={}); ts = []; cpu0 = cpu_seconds(p.pid)
        for i in ids:
            for n in (1, 2): t = time.perf_counter(); r = c.post(f"/api/v1/matches/{i}/rounds", json={"round_number": n, "red_points": 9, "blue_points": 3}); ts.append(time.perf_counter() - t); assert r.status_code == 201, r.text
        ts.sort(); print(" ", kind, "p50", round(ts[20] * 1000, 1), "p95", round(ts[38] * 1000, 1), "ms; CPU por pedido", round((cpu_seconds(p.pid) - cpu0) / 40 * 1000, 1), "ms; memoria", rss(p), "MB"); stop(p)
print("LOS DOS ESCRIBIENDO EN LA MISMA BASE")
fresh(); a, _ = boot("py", 9150, 5433, "tkd_b"); b, _ = boot("ru", 9151, 5433, "tkd_b")
async def race():
    ids = ready(dbs[0]); got = {}
    async with httpx.AsyncClient(headers=MESA, timeout=30) as h:
        for i in ids[:40]:
            for n in (1, 2):
                rs = await asyncio.gather(*[h.post(f"http://127.0.0.1:{p}/api/v1/matches/{i}/rounds", json={"round_number": n, "red_points": 9, "blue_points": 3}) for p in (9150, 9151, 9150, 9151)])
                k = tuple(sorted(r.status_code for r in rs)); got[k] = got.get(k, 0) + 1
    print("  4 envíos a la vez del mismo round:", got)
asyncio.run(race())
with dbs[0].connect() as c: T = c.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
live = lambda: httpx.get(f"http://127.0.0.1:9150/api/v1/tournaments/{T}/live", timeout=30)
i = ready(dbs[0])[0]; one = live().text
for n in (1, 2): r = httpx.post(f"http://127.0.0.1:9151/api/v1/matches/{i}/rounds", headers=MESA, json={"round_number": n, "red_points": 9, "blue_points": 3}); assert r.status_code == 201
time.sleep(2); print("  /live de Python 2 s después de que Rust cierra un combate: ¿cambió?", live().text != one)
httpx.patch(f"http://127.0.0.1:9150/api/v1/clubs/1", headers=OK, json={}); 
stop(a); stop(b)
