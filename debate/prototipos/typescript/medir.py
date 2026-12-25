import asyncio, os, re, signal, statistics as st, subprocess, sys, time
sys.argv = ["x"]; exec(open("/tmp/t-4/dos.py").read().split("fresh(); s = servers()")[0])
Q = "select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=(select max(id) from tournaments where status='IN_PROGRESS') and m.status='PENDING' and athlete_red_id is not null and athlete_blue_id is not null and not exists(select 1 from round_scores r where r.match_id=m.id) order by 1"
def ready(e):
    with e.connect() as c: return list(c.scalars(sa.text(Q)))
def boot(kind, port, dbport, db="tkd_t2"):
    env = {**os.environ, "CLOSING_EMAILS_WATCHER": "off", "PYTHONDONTWRITEBYTECODE": "1", "DATABASE_URL": f"postgresql+psycopg://taekwondo:taekwondo@localhost:{dbport}/{db}"}
    cmd = {"py": [sys.executable, "-W", "ignore", "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "error"], "rust": ["/tmp/b-2/target/release/servidor", str(port)],
           "ts": ["bash", "/tmp/t-4/sirve.sh", str(port), str(dbport)], "rw": ["bash", "/tmp/t-4/sirve_rw.sh", str(port), str(dbport)]}[kind]
    p = subprocess.Popen(cmd, cwd=APP, env=env, start_new_session=True)
    for _ in range(600):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=5).status_code == 200: break
        except httpx.HTTPError: pass
        time.sleep(.05)
    return p
def stop(p): os.killpg(p.pid, signal.SIGKILL); p.wait()
pool = None
def pileta(up):
    global pool
    if pool: stop(pool)
    pool = subprocess.Popen(["node", "/tmp/t-4/pileta.mjs", "9530", str(up), "tkd_t2"], start_new_session=True, stdout=subprocess.DEVNULL); time.sleep(.6)
def nopool():
    global pool
    if pool: stop(pool); pool = None
def ms(xs): xs = sorted(xs); return f"p50 {st.median(xs):.1f} p95 {xs[int(len(xs) * .95)]:.1f}"
