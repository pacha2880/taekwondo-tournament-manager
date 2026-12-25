import json, os, random, subprocess, sys, time
from datetime import datetime, timedelta, timezone
import httpx, jwt, sqlalchemy as sa
APP = "/home/claude/taekwondo-tournament-manager"; KEY = os.environ["SECRET_KEY"]
sys.path[:0] = [APP]
B = "postgresql+psycopg://taekwondo:taekwondo@localhost:5433/"
dbs = [sa.create_engine(B + d) for d in ("tkd_t", "tkd_t2")]
def fresh():
    for d in dbs: d.dispose()
    with sa.create_engine(B.replace("taekwondo:taekwondo", "postgres") + "postgres", isolation_level="AUTOCOMMIT").connect() as c:
        for d in ("tkd_t", "tkd_t2"):
            c.execute(sa.text(f"drop database if exists {d} with (force)")); c.execute(sa.text(f"create database {d} template tkd owner taekwondo"))
    for d in dbs:
        with d.begin() as c:
            for name, active, role in (("mesa1", True, "CONTROL_TABLE"), ("insp", True, "INSPECTOR"), ("jefe", True, "ADMIN"), ("baja", False, "CONTROL_TABLE"), ("nada", True, None)):
                uid = c.scalar(sa.text("insert into team_users(username,password_hash,is_active) values(:n,'x',:a) returning id"), {"n": name, "a": active})
                if role: c.execute(sa.text("insert into team_user_roles values(:u, cast(:r as teamrole))"), {"u": uid, "r": role})
def servers():
    env = {**os.environ, "CLOSING_EMAILS_WATCHER": "off"}
    s = [subprocess.Popen([sys.executable, "-W", "ignore", "-m", "uvicorn", "app.main:app", "--port", "9510", "--log-level", "error"], cwd=APP, env={**env, "DATABASE_URL": B + "tkd_t", "PYTHONDONTWRITEBYTECODE": "1"}),
         subprocess.Popen(["bash","/tmp/t-4/sirve.sh","9511","5433"], start_new_session=True)]
    for p in (9510, 9511):
        for _ in range(200):
            try: httpx.get(f"http://127.0.0.1:{p}/health"); break
            except httpx.HTTPError: time.sleep(.05)
    return s
now = datetime.now(timezone.utc)
def token(sub="admin", exp=timedelta(hours=1), key=KEY, alg="HS256", **more):
    p = {"iat": now, "exp": now + exp, "sub": sub, **more}
    return jwt.encode({k: v for k, v in p.items() if v is not None}, key, algorithm=alg)
OK = {"Authorization": f"Bearer {token()}"}
MESA = {"Authorization": f"Bearer {token('mesa1', team=True)}"}
clients = [httpx.Client(base_url=f"http://127.0.0.1:{p}", timeout=30) for p in (9510, 9511)]
seen, diffs, texts = 0, {}, 0
def send(match, body=None, headers=OK, raw=None, family="", more=None):
    global seen, texts
    kw = {"content": raw} if raw is not None else {"json": body} if body is not None else {}
    a, b = [c.post(f"/api/v1/matches/{match}/rounds", headers={**headers, **(more or {})}, **kw) for c in clients]
    seen += 1
    pick = lambda r: (r.status_code, r.headers.get("www-authenticate"), r.headers.get("content-type"), r.text)
    if pick(a) != pick(b): diffs.setdefault(family, []).append((match, (raw if raw is not None else body), pick(a), pick(b)))
    return a
def rows(engine):
    with engine.connect() as c:
        ms = c.execute(sa.text("select id,bracket_id,round_number,slot,athlete_red_id,athlete_blue_id,winner_id,next_match_id,status::text,forfeited_athlete_id,area_id,queue_position,phase::text,red_inspected,blue_inspected,finished_at is not null,win_method::text,result_recorded_by from matches order by id")).all()
        rs = c.execute(sa.text("select * from round_scores order by match_id,round_number")).all()
    return ms, rs
def main():
    with dbs[0].connect() as c:
        T = c.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
        ready = [r.id for r in c.execute(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' and athlete_red_id is not null and athlete_blue_id is not null and not exists(select 1 from round_scores r where r.match_id=m.id) order by 1"), {"t": T})]
        old = c.scalar(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=1 limit 1"))
    m = [x for x in ready][0]; good = {"round_number": 9, "red_points": 5, "blue_points": 3}
    for family, h in {"sin token": {}, "vencido": {"Authorization": "Bearer " + token(exp=timedelta(hours=-1))}, "vencido hace 20 s": {"Authorization": "Bearer " + token(exp=timedelta(seconds=-20))}, "otra clave": {"Authorization": "Bearer " + token(key="z" * 40)},
        "basura": {"Authorization": "Bearer abc"}, "vacío": {"Authorization": "Bearer"}, "basic": {"Authorization": "Basic abc"}, "minúscula": {"Authorization": "bearer " + token()}, "sin sub": {"Authorization": "Bearer " + token(sub=None)}, "sub número": {"Authorization": "Bearer " + token(sub=5)},
        "HS384": {"Authorization": "Bearer " + token(alg="HS384")}, "iat futuro": {"Authorization": "Bearer " + token(iat=now + timedelta(hours=1))}, "nbf futuro": {"Authorization": "Bearer " + token(nbf=now + timedelta(hours=1))}, "aud": {"Authorization": "Bearer " + token(aud="x")},
        "sin exp": {"Authorization": "Bearer " + jwt.encode({"sub": "admin"}, KEY)}, "mesa": MESA, "inspector": {"Authorization": "Bearer " + token("insp", team=True)}, "jefe": {"Authorization": "Bearer " + token("jefe", team=True)}, "baja": {"Authorization": "Bearer " + token("baja", team=True)},
        "sin rol": {"Authorization": "Bearer " + token("nada", team=True)}, "no existe": {"Authorization": "Bearer " + token("fantasma", team=True)}, "admin de equipo": {"Authorization": "Bearer " + token("admin", team=True)}, "mesa sin marca": {"Authorization": "Bearer " + token("mesa1")}, "team texto": {"Authorization": "Bearer " + token("mesa1", team="sí")}, "team uno": {"Authorization": "Bearer " + token("mesa1", team=1)}}.items():
        send(m, good, h, family="token: " + family); send(m, None, h, raw=b"{mal", family="token y cuerpo roto: " + family); send("abc", {}, h, family="token y ruta mala: " + family); send(m, None, h, raw=b"{mal", more={"content-type": "application/json"}, family="token y JSON roto: " + family)
    for p in ("abc", "0", "-1", "99999999", "2147483648", "-2147483649", "1.0", "1.5", "%2041", "99999999999999999999", "+5", "1_0", "true", str(old)): send(p, good, family="ruta " + p); send(p, {}, family="ruta y cuerpo " + p)
    vals = [None, "3", " 3 ", "x", "", "1.0", "1.5", "+3", "1_0", 3.0, 3.5, 1e3, 1e40, True, False, [], [1], {}, {"a": 1}, 2147483647, 2147483648, -2147483648, -2147483649, 10**19, 10**30, -10**30, 0, -1, "99999999999999999999999", "٣", "0x1", "1e3", "-0", -0.0]
    for f in good:
        for v in vals: send(m if f == "round_number" else ready[1], {**good, f: v}, family=f"valor {f}={v!r}"[:60])
        send(m, {k: v for k, v in good.items() if k != f}, family="falta " + f)
    for v in vals: send(m, {k: v for k in good}, family=f"los tres={v!r}"[:50])
    for body in ([], [1], "x", 3, True, {}, {"extra": 1}, {**good, "extra": "x"}): send(m, body, family=f"cuerpo {json.dumps(body)}")
    for raw in (b"", b"null", b"{", b"{mal", b'{"a":}', b'{"round_number":1,}', b"[1,", b'"x', b"\xff\xfe", b'{"round_number":NaN,"red_points":1,"blue_points":2}', b'{"round_number":9,"red_points":Infinity,"blue_points":2}', b"{} x", b" ", "{\"ñ\":1}".encode(), b'{"round_number":9,"round_number":8,"red_points":1,"blue_points":2}', b"nul"):
        send(m, None, raw=raw, more={"content-type": "application/json"}, family=f"crudo {raw!r}")
        send(m, None, raw=raw, family=f"crudo sin tipo {raw!r}")
    send(m, None, raw=json.dumps(good).encode(), more={"content-type": "text/plain"}, family="tipo text/plain"); send(m, None, raw=json.dumps(good).encode(), more={"content-type": "application/vnd.x+json"}, family="tipo +json")
    before = seen; formatos = dict(diffs)
    rng = random.Random(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
    with dbs[0].connect() as c: every = [r.id for r in c.execute(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t order by 1"), {"t": T})]
    count = {}
    done = set()
    for _ in range(1500):
        with dbs[0].connect() as c: r = c.execute(sa.text("select m.id, (select count(*) from round_scores r where r.match_id=m.id) n from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' and athlete_red_id is not null and athlete_blue_id is not null order by m.id"), {"t": T}).all()
        if not r: break
        x = rng.choice(r); mid, n = x.id, x.n + 1
        if rng.random() < .08: mid = rng.choice(every)
        if rng.random() < .05: n = rng.randint(1, 5)
        a = send(mid, {"round_number": n, "red_points": rng.randint(0, 12), "blue_points": rng.randint(0, 12)}, rng.choice([OK, MESA]), family="jugar"); count[a.status_code] = count.get(a.status_code, 0) + 1
    A, Z = rows(dbs[0]), rows(dbs[1])
    print(f"formato y permisos: {before} pedidos, {sum(len(v) for v in formatos.values()) } distintos en {len(formatos)} familias")
    print(f"jugar: {seen - before} pedidos {count}, {len(diffs.get('jugar', []))} distintos")
    print("combates distintos", sum(x != y for x, y in zip(A[0], Z[0])), "de", len(A[0]), "| rounds distintos", sum(x != y for x, y in zip(A[1], Z[1])) + abs(len(A[1]) - len(Z[1])), "de", len(A[1]))
    for f, d in diffs.items(): print("-", f, "\n   py", str(d[0][2])[:300], "\n   ru", str(d[0][3])[:330])
fresh(); s = servers()
try: main()
finally:
    import signal
    s[0].kill(); s[0].wait(); os.killpg(s[1].pid, signal.SIGKILL); s[1].wait()
