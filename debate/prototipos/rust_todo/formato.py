import copy, json, os, random, subprocess, sys, time, collections
import httpx
D = json.load(open("/tmp/b-3/openapi.json")); S = D["components"]["schemas"]
PY, RU = 9350, 9351
env = {**os.environ, "SECRET_KEY": "medida-local-solo-para-la-prueba-0123456789", "CLOSING_EMAILS_WATCHER": "off", "PYTHONDONTWRITEBYTECODE": "1", "SOLO_FORMATO": "1"}
procs = [subprocess.Popen([sys.executable, "-W", "ignore", "-m", "uvicorn", "oraculo:app", "--lifespan", "off", "--port", str(PY), "--log-level", "error"], cwd="/tmp/b-3", env=env),
         subprocess.Popen(["/tmp/b-3/target/release/servidor", str(RU)], env=env)]
C = [httpx.Client(base_url=f"http://127.0.0.1:{p}", timeout=5) for p in (PY, RU)]
for c in C:
    for _ in range(200):
        try: c.get("/api/v1/clubs/x"); break
        except httpx.HTTPError: time.sleep(.05)
BAD = [None, "", " ", "  a b  ", "x", "3", " 3 ", "1.0", "1.5", "+3", "1_0", "1e3", "true", "NO", "nan", "inf", 0, 1, 2, -1, 3.0, 3.5, 0.1, 10, 10.00001, 7.83512, 38.25, 1e3, 1e40, -0.0, 2147483647, 2147483648, 10**19, -10**30, True, False, [], [1], [None], {}, {"a": 1},
  "a" * 61, "a" * 121, "ñ" * 151, "2026-11-15", "2026-13-15", "2026-11-15T00:00:00", "2026-11-15T10:00:00", "2026-11-15T10:00:00Z", "2026-11-15T10:00:00-04:00", "2026-1-5", "15/11/2026", "2012-02-30", 20261115, 1700000000, 1.5e9,
  "male", "MALE", "kup_6", "points", "withdrawal", "1234567", " 1234567-1a ", "12", "1234567-", "#1E88E5", "#zzz", [1, 1], [1, 2, 1], ["admin", "admin"], ["admin", "x"], [3.55, "x"], ["2.5", 1.25], list(range(1, 300))]
def res(s):
    while "$ref" in s: s = S[s["$ref"].split("/")[-1]]
    return s
def good(s):
    s = res(s)
    if "anyOf" in s: return good(s["anyOf"][0])
    if "enum" in s: return s["enum"][-1]
    t = s.get("type")
    if t == "integer": return max(1, int(s.get("minimum", 1)))
    if t == "number": return 5.5
    if t == "boolean": return True
    if t == "array": return [good(s["items"]) + (i if isinstance(good(s["items"]), int) else 0) if isinstance(good(s["items"]), (int, float)) and not isinstance(good(s["items"]), bool) else good(s["items"]) for i in range(max(1, s.get("minItems", 1)))]
    if t == "string":
        if s.get("format") == "date": return "2012-03-14"
        if s.get("format") == "date-time": return "2027-05-10T09:00:00-04:00"
        if "pattern" in s: return "#1E88E5"
        return "a" * max(3, s.get("minLength", 1))
    return {k: good({**v, "pattern": None} if False else v) if k != "ci" else "1234567" for k, v in s.get("properties", {}).items()}
def paths(s, v, at=()):
    s = res(s)
    yield at, s
    if "anyOf" in s: s = res(s["anyOf"][0])
    if s.get("type") == "object" or "properties" in s:
        for k, p in s.get("properties", {}).items(): yield from paths(p, v.get(k), at + (k,))
    if s.get("type") == "array" and v: yield from paths(s["items"], v[0], at + (0,))
def put(v, at, new):
    v = copy.deepcopy(v)
    if not at: return new
    w = v
    for a in at[:-1]: w = w[a]
    w[at[-1]] = new; return v
def drop(v, at):
    v = copy.deepcopy(v); w = v
    for a in at[:-1]: w = w[a]
    del w[at[-1]]; return v
seen = collections.Counter(); diffs = collections.defaultdict(list); ops = collections.Counter(); rejected = 0
def norm(r):
    return (r.status_code, r.json() if r.status_code != 200 else "ok")
def send(opid, method, url, family, **kw):
    global rejected
    try: a, b = [c.request(method, url, **kw) for c in C]
    except httpx.HTTPError as e: print("FALLO", opid, url, str(kw)[:200], repr(e), flush=True); return
    seen[opid] += 1
    x, y = norm(a), norm(b)
    rejected += x[0] == 422
    if json.dumps(x, sort_keys=False) != json.dumps(y, sort_keys=False): diffs[family].append((opid, method, url, str(kw)[:200], x, y))
RAW = [b"", b"null", b"{", b"{mal", b'{"a":}', b'{"a":1,}', b"[1,", b"[1,]", b'"x', b'"a\\q"', b'"\x01"', b"{} x", b" ", b"nul", b"-", b"01", b"[1 2]", b'{"a" 1}', '{"ñ":1'.encode(), b'{"a":NaN}', b'{"a":1,"a":2}']
def fuzz(rng):
    for path, methods in D["paths"].items():
        for method, op in methods.items():
            method = method.upper(); opid = op["operationId"]; ops[opid] += 1
            if path.endswith(("/live", "/live/stream")): continue
            params = op.get("parameters", [])
            url = path
            for p in params:
                if p["in"] == "path": url = url.replace("{%s}" % p["name"], "7")
            need = {p["name"]: good(p["schema"]) for p in params if p["in"] == "query" and p.get("required")}
            body = op.get("requestBody", {}).get("content", {})
            js = body.get("application/json"); base = good(js["schema"]) if js else None
            kw = {"json": base} if js else {}
            if "application/x-www-form-urlencoded" in body:
                for f in ({}, {"username": "a"}, {"username": "", "password": "x"}, {"username": "a", "password": "b"}, {"username": "a", "password": "b", "grant_type": "x"}): send(opid, method, url, "formulario", data=f)
                continue
            send(opid, method, url, "bueno", params=need, **kw)
            for p in params:
                for v in ["abc", "0", "-1", "2147483648", "-2147483649", "1.0", "1.5", " 1", "+5", "1_0", "true", "9" * 25, "2147483647", "", "si", "yes", "a b"]:
                    if p["in"] == "path":
                        if v == "": continue
                        u = path
                        for q in params:
                            if q["in"] == "path": u = u.replace("{%s}" % q["name"], v.replace(" ", "%20") if q is p else "7")
                        send(opid, method, u, "ruta", params=need, **kw)
                    else: send(opid, method, url, "consulta", params={**need, p["name"]: v}, **kw)
                if p["in"] == "query" and p.get("required"): send(opid, method, url, "consulta", **kw)
            if not js: continue
            for raw in RAW:
                send(opid, method, url, f"crudo {raw!r}", content=raw, headers={"content-type": "application/json"}, params=need)
            send(opid, method, url, "tipo", content=json.dumps(base).encode(), headers={"content-type": "text/plain"}, params=need)
            send(opid, method, url, "extra", json={**base, "sobra": [1]} if isinstance(base, dict) else base, params=need)
            places = list(paths(js["schema"], base))
            for at, s in places:
                for v in BAD: send(opid, method, url, "campo " + str(res(s["anyOf"][0]).get("type") if "anyOf" in s else s.get("type")) + (" " + s.get("format", "") if s.get("format") else ""), json=put(base, at, v), params=need)
                if at and isinstance(at[-1], str): send(opid, method, url, "falta", json=drop(base, at), params=need)
            for _ in range(60):
                v = base
                for at, _s in rng.sample(places, min(len(places), 3)):
                    try: v = put(v, at, rng.choice(BAD))
                    except (TypeError, KeyError, IndexError): pass
                send(opid, method, url, "varios a la vez", json=v, params=need)
t = time.time()
try: fuzz(random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1))
finally: [p.kill() or p.wait() for p in procs]
tot = sum(seen.values()); bad = sum(map(len, diffs.values()))
print(f"{len(ops)} operaciones, {tot} pedidos ({rejected} rechazados con 422 por Python), {bad} distintos ({100*bad/tot:.2f} %), {time.time()-t:.0f} s")
for f, d in sorted(diffs.items(), key=lambda x: -len(x[1])):
    print(f"- {f}: {len(d)}")
    for o in d[:: max(1, len(d) // 3)][:3]: print("    ", o[0], o[2], o[3][-120:], "\n      py", json.dumps(o[4], ensure_ascii=False)[:260], "\n      ru", json.dumps(o[5], ensure_ascii=False)[:260])
