import json, os, random, statistics, subprocess, sys, time
import httpx, sqlalchemy as sa
B = "postgresql+psycopg://taekwondo:taekwondo@localhost:%s/tkd_b"
APP = "/home/claude/taekwondo-tournament-manager"
def boot(db_port):
    env = {**os.environ, "SECRET_KEY": "medida-local-solo-para-la-prueba-0123456789", "CLOSING_EMAILS_WATCHER": "off", "PYTHONDONTWRITEBYTECODE": "1", "DATABASE_URL": B % db_port}; env.pop("SOLO_FORMATO", None)
    ps = [subprocess.Popen([sys.executable, "-W", "ignore", "-m", "uvicorn", "app.main:app", "--port", "9360", "--log-level", "error"], cwd=APP, env=env), subprocess.Popen(["/tmp/b-3/target/release/servidor", "9361"], env=env)]
    cs = [httpx.Client(base_url=f"http://127.0.0.1:{p}", timeout=30) for p in (9360, 9361)]
    for c in cs:
        for _ in range(300):
            try: c.get("/api/v1/x"); break
            except httpx.HTTPError: time.sleep(.05)
    return ps, cs
def cpu(p): f = open(f"/proc/{p.pid}/stat").read().split(); return (int(f[13]) + int(f[14])) / os.sysconf("SC_CLK_TCK")
e = sa.create_engine(B % 5433)
q = lambda s: [r[0] for r in e.connect().execute(sa.text(s))]
ts, cats = q("select id from tournaments"), q("select id from categories where discipline='POOMSAE' and exists(select 1 from registrations r where r.category_id=categories.id)")
fights = q("select id from categories where discipline='SPARRING' order by id desc limit 5")
ps, cs = boot(5433); n = bad = 0; where = {}
try:
    for turn in range(int(sys.argv[1])):
        if turn:
            r = random.Random(turn); 
            with e.begin() as c:
                c.execute(sa.text("select setseed(:s)"), {"s": turn / 100})
                c.execute(sa.text("update registrations set weigh_in_status=(array['PENDING','CLEARED','DISQUALIFIED','NO_SHOW','CLEARED','CLEARED'])[1+floor(random()*6)::int]::weighinstatus"))
                c.execute(sa.text("update registrations set poomsae_absence=case when random()<.2 then 'NO_SHOW' when random()<.2 then 'WITHDRAWN' end where category_id in (select id from categories where discipline='POOMSAE')"))
                c.execute(sa.text("delete from poomsae_scores"))
                c.execute(sa.text("insert into poomsae_scores(registration_id,score,recorded_by,recorded_at) select r.id, round((5+random()*5)::numeric,4),'x',now() from registrations r join categories c on c.id=r.category_id where c.discipline='POOMSAE' and random()<.7"))
                c.execute(sa.text("update tournaments set points_gold=floor(random()*4), points_silver=floor(random()*4), points_bronze=floor(random()*3), points_without_fight=floor(random()*3), points_festival=floor(random()*2)"))
                c.execute(sa.text("update athletes set club_id=(select id from clubs where clubs.id>athletes.id*0 order by random() limit 1)"))
                c.execute(sa.text("update grade_groups set poomsae_min_gold=9, poomsae_min_silver=case when random()<.7 then 7 end, poomsae_min_bronze=case when random()<.7 then 6 end"))
        for u in [f"/api/v1/tournaments/{t}/{x}" for t in [*ts, 999] for x in ("podiums", "ranking")] + [f"/api/v1/categories/{c}/poomsae-ranking" for c in [*cats, *fights, 0]]:
            a, b = [c.get(u) for c in cs]; n += 1
            if (a.status_code, a.text) != (b.status_code, b.text): bad += 1; where.setdefault(u.rsplit("/")[-1], (u, a.status_code, a.text[:300], b.status_code, b.text[:300]))
    print(f"lecturas: {n} pedidos, {bad} distintos byte a byte", where)
    T = max(ts)
finally: [p.kill() or p.wait() for p in ps]
for port in (5433, 6001):
    ps, cs = boot(port)
    try:
        for name, u in (("podiums", f"/api/v1/tournaments/{T}/podiums"), ("ranking", f"/api/v1/tournaments/{T}/ranking")):
            for who, p, c in zip(("Python", "Rust"), ps, cs):
                [c.get(u) for _ in range(10)]; k = cpu(p); t = []
                for _ in range(150): s = time.perf_counter(); r = c.get(u); t.append(time.perf_counter() - s)
                print(port, name, who, r.status_code, len(r.content), f"p50 {1000*statistics.median(t):.1f} ms, CPU {1000*(cpu(p)-k)/150:.2f} ms")
    finally: [p.kill() or p.wait() for p in ps]
