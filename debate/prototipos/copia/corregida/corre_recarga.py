import asyncio, json, os, subprocess, sys, time
import httpx, sqlalchemy as sa
from http_medida import cpu_seconds, wait_until_up
from paginas import limit_cpu, CGROUP
from app.auth import create_access_token
PORT=os.environ.get("PUERTO","9311"); PY="http://127.0.0.1:"+PORT; BASE="tkd_fin_"+PORT
V={"nadie":([],None),"hoy+copia":(["--copia"],"hoy"),"hoy+copia+juntas":(["--copia","--juntas"],"hoy"),
"avance":(["--avance"],"avance"),"avance+copia":(["--avance","--copia"],"avance"),
"llave+copia":(["--avance","--copia"],"llave"),"llave+copia+juntas":(["--avance","--copia","--juntas"],"llave"),
"rastreo+copia":(["--avance","--copia","--juntas"],"rastreo"),"mezcla":(["--avance","--juntas"],"mezcla"),"mezcla+copia":(["--avance","--copia"],"mezcla"),"mezcla+copia+juntas":(["--avance","--copia","--juntas"],"mezcla")}
def base():
    for _ in range(40):
        try:
            with sa.create_engine("postgresql+psycopg://postgres@localhost:5433/postgres",isolation_level="AUTOCOMMIT").connect() as db:
                db.execute(sa.text(f"drop database if exists {BASE} with (force)")); db.execute(sa.text(f"create database {BASE} template tkd_fin_molde owner taekwondo")); return
        except sa.exc.OperationalError: time.sleep(.5)
    raise SystemExit("no hubo copia")
async def mesa(ms,tok,pausa,espera,lim):
    await asyncio.sleep(espera); t=[];f=[]
    async with httpx.AsyncClient(base_url=PY,timeout=30,headers={"Authorization":"Bearer "+tok},limits=httpx.Limits(keepalive_expiry=2)) as h:
        for m in ms:
            for n in (1,2):
                a=time.perf_counter()
                try:
                    r=await h.post(f"/api/v1/matches/{m}/rounds",json={"round_number":n,"red_points":9,"blue_points":3})
                    if r.status_code!=201: f.append(r.status_code)
                except httpx.HTTPError as e: f.append(type(e).__name__)
                
                g=lambda u,**k: h.get("/api/v1"+u,**k)
                cat=CAT[m]; await asyncio.gather(g(f"/categories/{cat}"),g(f"/categories/{cat}/bracket"),g(f"/registrations?category_id={cat}")); await g(f"/tournaments/{TT}"); (await PUBC.get(PY+f"/api/v1/tournaments/{TT}/podiums")).raise_for_status()
                t.append(time.perf_counter()-a); await asyncio.sleep(max(0,pausa-t[-1]))
                if time.perf_counter()>lim: return t,f
    return t,f
def corre(nombre,tasa,pausa=1,cpu=.5,seg=15,cada=0,modo="hoy",extra=()):
    base(); flags,tipo=V[nombre]; flags=[*flags,*extra]; adm=None
    e=sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{BASE}")
    with e.connect() as db:
        tid=db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
        ms=list(db.scalars(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' and b.category_id is not null and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id"),{"t":tid}))
    e.dispose()
    env={**os.environ,"DATABASE_URL":f"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/{BASE}","CLOSING_EMAILS_WATCHER":"off"}
    p=subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto",PORT,*flags],cwd="/tmp/fin",env=env); pub=None
    try:
        wait_until_up(PY); limit_cpu(p.pid,cpu); g=CGROUP/f"medida-{p.pid}-{cpu}"
        httpx.get(PY+"/api/v1/tournaments")
        if tipo:
            pub=subprocess.Popen(["node","publico.mjs",PY,tipo,str(tasa),str(seg),str(tid)],cwd="/tmp/fin",stdout=subprocess.PIPE,text=True); assert pub.stdout.readline().strip()=="lista"
        global CAT,TT,PUBC
        TT=tid; PUBC=httpx.AsyncClient(timeout=30,limits=httpx.Limits(keepalive_expiry=2)); e2=sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{BASE}",poolclass=sa.pool.NullPool)
        with e2.connect() as db: CAT=dict(tuple(x) for x in db.execute(sa.text("select m.id,b.category_id from matches m join brackets b on b.id=m.bracket_id")))
        T0=time.perf_counter(); c0=cpu_seconds(p.pid); tok=create_access_token("admin")
        if cada: adm=subprocess.Popen(["node","admin.mjs",PY,tok,str(cada),str(seg),str(tid),modo],cwd="/tmp/fin",stdout=subprocess.PIPE,text=True); assert adm.stdout.readline().strip()=="lista"
        async def todas(): return await asyncio.gather(*[mesa(ms[i::4],tok,pausa,i*pausa/4+.5,T0+seg-1) for i in range(4)])
        rs=asyncio.run(todas()); el=time.perf_counter()-T0; c1=cpu_seconds(p.pid)
        t=sorted(x for r in rs for x in r[0]); f=[x for r in rs for x in r[1]]; q=lambda x: round(1000*t[min(len(t)-1,int(len(t)*x))])
        o={"variante":nombre,"paginas_s":tasa,"pausa":pausa,"cpu":cpu,"rounds":len(t),"fallos":f,"p50":q(.5),"p95":q(.95),"max":q(1),"cpu_usada":round((c1-c0)/el/cpu,2),"publico":json.loads(pub.communicate(timeout=60)[0]) if pub else None,"admin_cada_s":cada,"modo":modo,"extra":list(extra),"admin":json.loads(adm.communicate(timeout=60)[0]) if adm else None}
        print(json.dumps(o,ensure_ascii=False),flush=True); open("/tmp/fin/r_"+PORT+".jsonl","a").write(json.dumps(o,ensure_ascii=False)+"\n")
    finally:
        if pub: pub.kill()
        if adm: adm.kill()
        p.kill(); p.wait(); time.sleep(.2)
        try: g.rmdir()
        except Exception: pass
if __name__=="__main__":
    for a in sys.argv[1:]:
        n,r,c,m,*x=a.split(":"); corre(n,float(r),cada=float(c),modo=m,extra=tuple("--"+y for y in x[0].split(",")) if x and x[0] else ())
