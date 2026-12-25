exec(open("/tmp/t-4/medir.py").read())
CASES = [("py", 9514, 6001), ("rust", 9515, 6001), ("ts", 9516, 9530), ("ts", 9517, 6001)]
for rep in range(2):
    for kind, port, dbport in CASES:
        nopool(); fresh()
        if dbport == 9530: pileta(6001)
        p = boot(kind, port, dbport); c = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers=MESA, timeout=30)
        try:
            h = []; one = []; two = []
            for _ in range(30): t = time.perf_counter(); c.get("/health"); h.append(1000 * (time.perf_counter() - t))
            for i, m in enumerate(ready(dbs[1])[:35]):
                for n, box in ((1, one), (2, two)):
                    t = time.perf_counter(); r = c.post(f"/api/v1/matches/{m}/rounds", json={"round_number": n, "red_points": 9, "blue_points": 3}); assert r.status_code == 201, r.text
                    if i >= 5: box.append(1000 * (time.perf_counter() - t))
                    time.sleep(.01)
            print(kind, dbport, "| health", ms(h), "| round 1", ms(one), "| round que termina", ms(two), "| todos", ms(one + two), flush=True)
        finally: stop(p)
nopool()
