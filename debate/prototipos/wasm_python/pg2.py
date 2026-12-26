CPUT = globals().get("CPUT") or __import__("time").process_time
import os
SQ="d.db"; src=open("/x/app.py").read() if os.path.exists("/x/app.py") else open("app.py").read()
os.environ.update(ADMIN_USERNAME="admin", ADMIN_PASSWORD="medida-local-larga-123")
src=src.split("async def corre():")[0]
exec(src)
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
HOST="127.0.0.1"; PORT=int(os.environ.get("PGP","6001"))
eng=create_engine(f"postgresql+{'pg8000' if W else 'psycopg'}://taekwondo:taekwondo@{HOST}:{PORT}/tkd_pr", poolclass=NullPool); SessionLocal.configure(bind=eng)
MB("con el controlador de Postgres")
from app.auth import create_access_token
import json, hashlib
TOK=create_access_token("admin").encode()
async def llama(met,path,body=None):
    p,_,q=path.partition("?"); out=[]; st=[]; b=json.dumps(body).encode() if body is not None else b""
    async def rec(): return {"type":"http.request","body":b,"more_body":False}
    async def snd(x):
        if x["type"]=="http.response.start": st.append(x["status"])
        else: out.append(x.get("body",b""))
    h=[(b"host",b"x"),(b"authorization",b"Bearer "+TOK),(b"content-type",b"application/json")]
    try: await m.app({"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":met,"scheme":"http","path":p,"raw_path":p.encode(),"query_string":q.encode(),"root_path":"","headers":h,"client":("1",1),"server":("x",80),"state":{}},rec,snd)
    except Exception as e:
        if not st: return 599,repr(e)[:200].encode()
    return st[0],b"".join(out)
async def corre():
    from app.database import SessionLocal as S
    with S() as s:
        T=s.scalar(text("select max(id) from tournaments where status='IN_PROGRESS'"))
        B=s.scalar(text("select b.category_id from brackets b join categories c on c.id=b.category_id where c.tournament_id=:t order by b.size desc limit 1"),{"t":T})
        P=s.scalars(text("select m.id from matches m join brackets b on b.id=m.bracket_id join categories c on c.id=b.category_id where c.tournament_id=:t and m.status not in ('FINISHED','BYE','WALKOVER','NO_CONTEST') and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists(select 1 from round_scores r where r.match_id=m.id) order by m.id"),{"t":T}).all()
    print("combates listos",len(P))
    R=[("torneos","/api/v1/tournaments"),("categorías con inscritos",f"/api/v1/categories?tournament_id={T}&has_registrants=true"),("llave más grande",f"/api/v1/categories/{B}/bracket"),("podios",f"/api/v1/tournaments/{T}/podiums"),("inscripciones",f"/api/v1/registrations?tournament_id={T}")]
    for name,u in R:
        s,b=await llama("GET",u); x=[]; c=[]
        for _ in range(3 if name=="inscripciones" else 12):
            t=time.perf_counter(); k=CPUT(); s,b=await llama("GET",u); x.append(time.perf_counter()-t); c.append(CPUT()-k)
        x.sort(); c.sort(); print(f"{name:28s} {s} {len(b)} B {hashlib.md5(json.dumps(json.loads(b),sort_keys=True).encode()).hexdigest()[:6]} p50 {x[len(x)//2]*1000:.0f} ms, CPU {c[len(c)//2]*1000:.0f} ms")
    MB("tras las rutas")
    return P
async def escribe(P):
    x=[]
    for i in P[:10]:
        t=time.perf_counter(); s,b=await llama("POST",f"/api/v1/matches/{i}/rounds",{"round_number":1,"red_points":9,"blue_points":3}); x.append(time.perf_counter()-t)
        if s!=201: print(s,b[:200])
    x.sort(); print("guardar un round p50",round(x[len(x)//2]*1000),"ms"); MB("tras guardar")
async def carrera(P):
    from collections import Counter
    c=Counter(); t=time.perf_counter()
    for i in P[10:30]:
        r=await asyncio.gather(*[llama("POST",f"/api/v1/matches/{i}/rounds",{"round_number":1,"red_points":9-k,"blue_points":3}) for k in (0,1)]); c[tuple(sorted(s for s,_ in r))]+=1
    print("dos a la vez, mismo round:",dict(c), round(time.perf_counter()-t,1),"s")
async def junto(P):
    T=None
    t=time.perf_counter(); r=await asyncio.gather(*[llama("GET","/api/v1/tournaments") for _ in range(12)]); print("12 a la vez", {s for s,_ in r}, round((time.perf_counter()-t)*1000),"ms"); MB("tras 12 a la vez")
async def todo():
    P=await corre(); await escribe(P); await carrera(P); await junto(P)
async def contrasena():
    n=int(os.environ.get("ARG","19")); a=bytearray(n<<20); MB(f"con {n} MiB tomados"); del a
