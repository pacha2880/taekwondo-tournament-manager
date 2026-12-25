exec(open("/tmp/t-4/medir.py").read())
def workerds(p):
    tot = 0
    for d in os.listdir("/proc"):
        if d.isdigit():
            try: f = open(f"/proc/{d}/stat").read(); name = f[f.index("(") + 1:f.rindex(")")]; r = f[f.rindex(")") + 2:].split()
            except OSError: continue
            if int(r[3]) == p.pid and name.startswith("workerd"): tot += int(r[11]) + int(r[12])
    return tot * 10
fresh(); T = dbs[1].connect().scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
for rep in range(2):
    for kind, port in (("ts", 9516), ("rw", 9518)):
        p = boot(kind, port, 5433); c = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30); u = f"/api/v1/categories?tournament_id={T}&has_registrants=true"
        for _ in range(100): c.get(u); c.get("/health")
        a = workerds(p); [c.get(u) for _ in range(200)]; b = workerds(p); [c.get("/health") for _ in range(200)]; d = workerds(p)
        print(kind, "CPU de workerd por lectura", (b - a) / 200, "ms; por /health", (d - b) / 200, "ms", flush=True); stop(p)
