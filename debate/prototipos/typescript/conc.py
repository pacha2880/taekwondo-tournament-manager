exec(open("/tmp/t-4/medir.py").read())
fresh(); pileta(6001); ts = boot("ts", 9516, 9530); py = boot("py", 9514, 6001, "tkd_t2"); rw = boot("rw", 9518, 9530)
async def race(ports, label, ids):
    got = {}
    async with httpx.AsyncClient(headers=MESA, timeout=30) as h:
        for i in ids:
            for n in (1, 2):
                rs = await asyncio.gather(*[h.post(f"http://127.0.0.1:{p}/api/v1/matches/{i}/rounds", json={"round_number": n, "red_points": 9 - k, "blue_points": 3}) for k, p in enumerate(ports)])
                k = tuple(sorted(r.status_code for r in rs)); got[k] = got.get(k, 0) + 1
    print(label, got, flush=True)
    with dbs[1].connect() as c: print("   rounds en la base", c.scalar(sa.text("select count(*) from round_scores where match_id = any(:i)"), {"i": ids}), "de", 2 * len(ids), "| combates cerrados", c.scalar(sa.text("select count(*) from matches where id = any(:i) and status='FINISHED'"), {"i": ids}))
try:
    ids = ready(dbs[1])
    asyncio.run(race((9516, 9516), "dos celulares, TypeScript", ids[:30])); asyncio.run(race((9516, 9514, 9516, 9514), "dos en TypeScript y dos en Python, misma base", ids[30:60]))
    with dbs[1].connect() as c:
        T = c.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'")); all_t = c.scalars(sa.text("select id from tournaments order by 1")).all()
    def same(x):
        return x.json()
    bad = 0
    for t in all_t:
        for q in ("", "&has_registrants=true"):
            u = f"/api/v1/categories?tournament_id={t}{q}"
            a, b = [httpx.get(f"http://127.0.0.1:{p}{u}", headers=OK, timeout=30) for p in (9514, 9516)]
            if a.json() != b.json():
                bad += 1; d = [(x, y) for x, y in zip(a.json(), b.json()) if x != y]; print("distinto", t, q, len(a.json()), len(b.json()), d[:1])
    print("lecturas iguales", 2 * len(all_t) - bad, "de", 2 * len(all_t), "| bytes", len(a.content), len(b.content))
    for rep in range(2):
        for name, port in (("py", 9514), ("ts", 9516), ("rust worker", 9518)):
            c = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30); u = f"/api/v1/categories?tournament_id={T}&has_registrants=true"; c.get(u); x = []; h = []
            for _ in range(60):
                s = time.perf_counter(); r = c.get(u); x.append(1000 * (time.perf_counter() - s)); assert r.status_code == 200, r.text
                s = time.perf_counter(); c.get("/health"); h.append(1000 * (time.perf_counter() - s))
            print("categorías con inscritos", name, ms(x), "| health", ms(h), len(r.json()), "filas", flush=True)
finally:
    for p in (ts, py, rw): stop(p)
    nopool()
