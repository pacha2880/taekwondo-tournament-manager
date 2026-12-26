import sys, os, time, asyncio, gc
os.environ.update(SECRET_KEY="medida-local-solo-para-la-prueba-0123456789", CLOSING_EMAILS_WATCHER="off", DATABASE_URL="sqlite:///d.db", APP_ENV="development")
W = sys.platform == "emscripten"
import types
if W:
    # argon2 no se importa: la contraseña del equipo queda fuera del camino
    a=types.ModuleType("argon2"); e=types.ModuleType("argon2.exceptions")
    class PasswordHasher:
        def __init__(s,*x,**k): pass
        def hash(s,p): return "no"
    a.PasswordHasher=PasswordHasher
    for n in ("InvalidHashError","VerificationError","VerifyMismatchError","InvalidHash"): setattr(e,n,type(n,(Exception,),{})); setattr(a,n,getattr(e,n))
    a.exceptions=e; sys.modules["argon2"]=a; sys.modules["argon2.exceptions"]=e
print(len(sys.modules));t0=time.perf_counter()
import fastapi, sqlalchemy.orm, httpx, jwt
MB("fastapi, sqlalchemy, httpx y jwt")
import app.main as m
from app.database import SessionLocal, connect_to
connect_to(os.environ["DATABASE_URL"])
MB("app.main"); print("importar", round(time.perf_counter()-t0,2),"s")
import anyio.to_thread, starlette.concurrency, fastapi.concurrency
async def directo(f,*a,abandon_on_cancel=False,cancellable=None,limiter=None): return f(*a)
anyio.to_thread.run_sync=directo
async def pide(path):
    p,_,q=path.partition("?"); out=[]; st=[]
    async def rec(): return {"type":"http.request","body":b"","more_body":False}
    async def snd(x):
        if x["type"]=="http.response.start": st.append(x["status"])
        else: out.append(x.get("body",b""))
    await m.app({"type":"http","asgi":{"version":"3.0"},"http_version":"1.1","method":"GET","scheme":"http","path":p,"raw_path":p.encode(),"query_string":q.encode(),"root_path":"","headers":[(b"host",b"x")],"client":("1",1),"server":("x",80),"state":{}},rec,snd)
    return st[0],b"".join(out)
async def corre():
    import sqlite3
    c=sqlite3.connect("d.db"); T=c.execute("select max(id) from tournaments where status='IN_PROGRESS'").fetchone()[0]
    B=c.execute("select category_id from registrations r join categories c on c.id=r.category_id where c.tournament_id=? group by 1 order by count(*) desc limit 1",(T,)).fetchone()[0]
    R=[("torneos","/api/v1/tournaments"),("categorías con inscritos",f"/api/v1/categories?tournament_id={T}&has_registrants=true"),("llave más grande",f"/api/v1/categories/{B}/bracket"),("podios",f"/api/v1/tournaments/{T}/podiums"),("en vivo, rehecha y en caché",f"/api/v1/tournaments/{T}/live")]
    import hashlib
    for name,u in R:
        t=time.perf_counter(); s,b=await pide(u); first=time.perf_counter()-t; x=[]
        for _ in range(12 if W else 40):
            t=time.perf_counter(); s,b=await pide(u); x.append(time.perf_counter()-t)
        x.sort(); print(f"{name:30s} {s} {len(b)} B {hashlib.md5(b).hexdigest()[:6]} primera {first*1000:.0f} ms, p50 {x[len(x)//2]*1000:.1f} ms"); 
    MB("tras las rutas")
    for _ in range(150): await pide(R[2][1])
    MB("tras 150 llaves más")
