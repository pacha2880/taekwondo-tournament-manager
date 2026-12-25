import asyncio, json, os, subprocess, sys, time
import httpx, sqlalchemy as sa
from http_medida import cpu_seconds, wait_until_up
from paginas import limit_cpu, CGROUP
from app.auth import create_access_token
PY="http://127.0.0.1:9350"; BASE="tkd_b"; SU="postgresql+psycopg://postgres@localhost:5433/"
PUB=httpx.Limits(keepalive_expiry=2,max_connections=100)
def base():
    with sa.create_engine(SU+"postgres",isolation_level="AUTOCOMMIT").connect() as db:
        db.execute(sa.text(f"drop database if exists {BASE} with (force)")); db.execute(sa.text(f"create database {BASE} template tkd_b_molde owner taekwondo"))
Q="""select m.id,b.category_id,m.round_number,b.size,coalesce(m.athlete_red_id,0),coalesce(m.athlete_blue_id,0) from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' and b.category_id is not null and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id"""
def abre(flags):
    base(); e=sa.create_engine(SU+BASE,poolclass=sa.pool.NullPool)
    with e.connect() as db:
        tid=db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'")); ms=[tuple(r) for r in db.execute(sa.text(Q),{"t":tid})]
    env={**os.environ,"DATABASE_URL":f"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/{BASE}","CLOSING_EMAILS_WATCHER":"off"}
    p=subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto","9350",*flags],env=env); wait_until_up(PY); limit_cpu(p.pid,.5); httpx.get(PY+"/api/v1/tournaments"); return p,tid,ms
def cierra(p,*o):
    for x in o:
        if x: x.kill()
    p.kill(); p.wait(); time.sleep(.2)
    try: (CGROUP/f"medida-{p.pid}-0.5").rmdir()
    except OSError: pass
H={"Authorization":"Bearer "+create_access_token("admin")}
async def refresca(h,c,tid,cat):
    "lo que pide admin/categorias/[id]/page.tsx tras refresh()"
    r=await asyncio.gather(h.get(f"/api/v1/categories/{cat}",headers=H),h.get(f"/api/v1/categories/{cat}/bracket",headers=H),h.get(f"/api/v1/registrations?category_id={cat}",headers=H))
    r.append(await h.get(f"/api/v1/tournaments/{tid}",headers=H)); r.append(await c.get(f"/api/v1/tournaments/{tid}/podiums"))
    assert all(x.status_code==200 for x in r),[x.status_code for x in r]; return r
async def panel(h,tid):
    "admin/torneos/[id]/page.tsx"
    G=lambda u: h.get(u,headers=H); a=time.perf_counter()
    await asyncio.gather(G(f"/api/v1/tournaments/{tid}"),G(f"/api/v1/registrations?tournament_id={tid}"))
    cs=(await G(f"/api/v1/categories?tournament_id={tid}&has_registrants=true")).json()
    await asyncio.gather(*[G(f"/api/v1/categories/{x['id']}/bracket") for x in cs if x["has_bracket"]])
    await asyncio.gather(G(f"/api/v1/tournaments/{tid}/exhibition-brackets"),G(f"/api/v1/tournaments/{tid}/exhibition-candidates")); return time.perf_counter()-a
async def mesa(i,ms,tid,fin,con_panel,o):
    await asyncio.sleep(.5+i/4)
    async with httpx.AsyncClient(base_url=PY,timeout=40,limits=PUB) as h:
        for m,cat,*_ in ms:
            for n in (1,2):
                if time.perf_counter()>fin: return
                a=time.perf_counter(); r=await h.post(f"/api/v1/matches/{m}/rounds",headers=H,json={"round_number":n,"red_points":9,"blue_points":3}); o["post"].append(time.perf_counter()-a)
                if r.status_code!=201: o["mal"].append(r.status_code)
                await refresca(h,h,tid,cat); d=time.perf_counter()-a; o["ve"].append(d); await asyncio.sleep(max(0,1-d))
            if con_panel and (con_panel!="una" or i==0): o["panel"].append(await panel(h,tid))
def corre(flags,tipo,tasa,con_panel,seg=15):
    p,tid,ms=abre(flags); pub=None
    try:
        if tipo!="nada":
            pub=subprocess.Popen(["node","publico.mjs",PY,tipo,str(tasa),str(seg),str(tid)],stdout=subprocess.PIPE,text=True); assert pub.stdout.readline().strip()=="lista"
        o={"post":[],"ve":[],"panel":[],"mal":[]}; t0=time.perf_counter(); c0=cpu_seconds(p.pid)
        async def go(): await asyncio.gather(*[mesa(i,ms[i::4],tid,t0+seg-1,con_panel,o) for i in range(4)])
        asyncio.run(go()); cpu=(cpu_seconds(p.pid)-c0)/(time.perf_counter()-t0)/.5
        q=lambda t,x: round(1000*sorted(t)[min(len(t)-1,int(len(t)*x))]) if t else None
        print(json.dumps({"flags":flags,"pub":tipo,"tasa":tasa,"panel":con_panel,"n":len(o["post"]),"post_p50_p95":[q(o["post"],.5),q(o["post"],.95)],"hasta_verlo_p50_p95_max":[q(o["ve"],.5),q(o["ve"],.95),q(o["ve"],1)],"panel_p50_max":[q(o["panel"],.5),q(o["panel"],1)],"mal":o["mal"],"cpu":round(cpu,2),"publico":pub and json.loads(pub.communicate(timeout=60)[0])}),flush=True)
    finally: cierra(p,pub)
if __name__=="__main__":
    for a in sys.argv[1:]:
        f,t,r,x=a.split(":"); corre(["--"+k for k in f.split("+") if k],t,int(r),(x if x in("si","una") else False),24 if x!="no" else 15)
