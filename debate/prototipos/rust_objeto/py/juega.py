"""La misma partida al azar en Python+Postgres y en Rust+objeto. Compara cada respuesta y el estado final, y devuelve el objeto a Postgres."""
import sys, json, httpx, random, collections, datetime, psycopg
sys.path[:0]=["/home/claude/taekwondo-tournament-manager"]
from app.auth import create_access_token
tok=lambda s,**k:{"Authorization":f"Bearer {create_access_token(s,**k)}"}
import inspect, jwt, os, time
def mk(s,team): n=int(time.time()); return {"Authorization":"Bearer "+jwt.encode({"sub":s,"iat":n,"exp":n+3600,**({"team":True} if team else {})},os.environ["SECRET_KEY"],algorithm="HS256")}
WHO=[mk("admin",False),mk("mesa1",True),mk("insp",True),mk("nadie",True),{}]
py=httpx.Client(base_url="http://127.0.0.1:9560/api/v1",timeout=60); cf=httpx.Client(base_url="http://127.0.0.1:9550/objeto",timeout=60)
DB="host=localhost port=5433 user=taekwondo password=taekwondo dbname="
rng=random.Random(4); db=psycopg.connect(DB+"tkd_r",autocommit=True); codes=collections.Counter(); bad=[]
allm=[i for i,in db.execute("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=5")]
n=0
def send(mid,body,h,raw=None):
    global n; n+=1
    kw={"content":raw,"headers":{**h,"content-type":"application/json"}} if raw is not None else {"json":body,"headers":h}
    a=py.post(f"/matches/{mid}/rounds",**kw); b=cf.post(f"/matches/{mid}/rounds",**kw)
    codes[a.status_code]+=1
    if (a.status_code,a.json())!=(b.status_code,b.json() if b.status_code!=500 else b.text): bad.append((mid,body,raw,a.status_code,a.text[:200],b.status_code,b.text[:200]))
while True:
    r=db.execute("select m.id,(select count(*) from round_scores r where r.match_id=m.id) from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=5 and m.status='PENDING' and athlete_red_id is not null and athlete_blue_id is not null order by 1").fetchall()
    if not r or n>1500: break
    mid,k=rng.choice(r); k+=1
    if rng.random()<.1: mid=rng.choice(allm)
    if rng.random()<.07: k=rng.randint(-1,5)
    body={"round_number":k,"red_points":rng.randint(0,12),"blue_points":rng.randint(0,12)}
    if rng.random()<.08: body[rng.choice(list(body))]=rng.choice(["x",None,1.5,"3",10**12])
    if rng.random()<.03: body.pop(rng.choice(list(body)))
    send(mid if rng.random()>.02 else 99999,body,rng.choices(WHO,[60,30,3,3,3])[0])
print("partida:",n,"pedidos",dict(codes),"distintos:",len(bad)); [print("  ",b) for b in bad[:3]]
admin=psycopg.connect("host=localhost port=5433 user=postgres dbname=postgres",autocommit=True)
admin.execute("drop database if exists tkd_r_vuelta"); admin.execute("create database tkd_r_vuelta template tkd owner taekwondo")
back=psycopg.connect("host=localhost port=5433 user=postgres dbname=tkd_r_vuelta"); t0=time.time()
tables=[t for t,in db.execute("select relname from pg_class where relkind='r' and relnamespace='public'::regnamespace and relname<>'alembic_version'")]
back.execute("set session_replication_role=replica"); back.execute("truncate "+",".join(tables))
total=diff=0
for t in tables:
    cols=db.execute("select column_name,udt_name from information_schema.columns where table_name=%s and table_schema='public' order by ordinal_position",(t,)).fetchall()
    rows=cf.get(f"/volcar/{t}").json(); total+=len(rows)
    fix=lambda v,u: None if v is None else bool(v) if u=="bool" else v/10000 if u=="numeric" else v[:26] if u=="timestamp" else v
    ph=",".join(f"%s::text::{u}" if u in("timestamp","date","json") or u not in("int4","float8","bool","numeric","varchar","text") else "%s" for _,u in cols)
    with back.cursor() as cur: cur.executemany(f"insert into {t} ({','.join(c for c,_ in cols)}) values ({ph})",[[fix(v,u) for v,(_,u) in zip(r,cols)] for r in rows])
back.commit()
seconds=time.time()-t0
for t in tables:
    key=" order by 1,2"
    x,y=[[dict(zip([d.name for d in cu.description],r)) for r in cu.fetchall()] for cu in (db.execute(f"select * from {t}{key}"),back.execute(f"select * from {t}{key}"))]
    for a,b in zip(x,y):
        for q in ("finished_at",): 
            if q in a: a[q],b[q]=a[q] is not None and a[q].year==2026,b[q] is not None and b[q].year==2026
        diff+=a!=b
    diff+=abs(len(x)-len(y))
print(f"vuelta a Postgres: {total} filas en {seconds:.2f} s, filas distintas de la base que jugó Python: {diff}")
