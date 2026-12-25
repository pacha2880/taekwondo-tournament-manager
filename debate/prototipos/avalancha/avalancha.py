import asyncio, json, os, shutil, signal, subprocess, sys, time
import httpx, sqlalchemy as sa
from http_medida import cpu_seconds, wait_until_up
from paginas import limit_cpu, CGROUP
from app.auth import create_access_token
AQUI="/tmp/c-2r"; BASE="tkd_c2r"; PY="http://127.0.0.1:9190"; BORDE="http://127.0.0.1:9192"
A=["servidor_a.py"]; C=["servidor_c.py","--pedidos-a-la-vez","12"]
V={"nadie":(A+["--foto"],None),"foto":(A+["--foto"],"foto"),"foto etag":(A+["--foto"],"etag"),"foto kike":(A+["--foto"],"kike"),
 "resumen":(A+["--pedidos-a-la-vez","12","--con-resumen"],"resumen"),"solo resumen":(A+["--pedidos-a-la-vez","12","--con-resumen"],"solo_resumen"),
 "borde":(C+["--avisar",BORDE],"pagina"),"borde kike":(C+["--avisar",BORDE],"kike")}
def base():
    with sa.create_engine("postgresql+psycopg://postgres@localhost:5433/postgres",isolation_level="AUTOCOMMIT").connect() as db:
        db.execute(sa.text(f"drop database if exists {BASE} with (force)")); db.execute(sa.text(f"create database {BASE} template tkd owner taekwondo"))
def borde():
    shutil.rmtree(AQUI+"/estado",ignore_errors=True)
    env={k:v for k,v in os.environ.items() if "proxy" not in k.lower()}|{"WRANGLER_SEND_METRICS":"false","CI":"1"}
    p=subprocess.Popen(["/home/claude/work/wpy/node_modules/.bin/wrangler","dev","--port","9192","--inspector-port","9193","--ip","127.0.0.1","--persist-to",AQUI+"/estado","--show-interactive-dev-session=false"],cwd=AQUI+"/borde",env=env,stdout=open(AQUI+"/wrangler.log","w"),stderr=subprocess.STDOUT,start_new_session=True)
    for _ in range(300):
        try:
            if httpx.get(BORDE+"/nada",timeout=1).status_code==404: return p
        except httpx.HTTPError: pass
        time.sleep(.1)
    raise SystemExit("sin borde")
async def mesa(ms,tok,pausa,espera):
    await asyncio.sleep(espera); t=[];f=[]
    async with httpx.AsyncClient(base_url=PY,timeout=30,headers={"Authorization":"Bearer "+tok}) as h:
        for m in ms:
            for n in (1,2):
                a=time.perf_counter()
                try:
                    r=await h.post(f"/api/v1/matches/{m}/rounds",json={"round_number":n,"red_points":9,"blue_points":3}); 
                    if r.status_code!=201: f.append(r.status_code)
                except httpx.HTTPError as e: f.append(type(e).__name__)
                t.append(time.perf_counter()-a); await asyncio.sleep(max(0,pausa-t[-1]))
                if time.perf_counter()-T0>LIM: return t,f
    return t,f
def corre(nombre,tasa,cpu=.5,seg=15):
    global T0,LIM
    base(); flags,tipo=V[nombre]
    with sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{BASE}").connect() as db:
        tid=db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
        ms=list(db.scalars(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' and b.category_id is not null and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id"),{"t":tid}))
    env={**os.environ,"DATABASE_URL":f"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/{BASE}","CLOSING_EMAILS_WATCHER":"off"}
    p=subprocess.Popen([sys.executable,"-W","ignore",flags[0],"--puerto","9190",*flags[1:]],cwd=AQUI,env=env); b=None; pub=None
    try:
        wait_until_up(PY); b=borde() if "borde" in nombre else None
        limit_cpu(p.pid,cpu); g=CGROUP/f"medida-{p.pid}-{cpu}"
        if tipo:
            pub=subprocess.Popen(["node","publico.mjs",BORDE if b else PY,tipo,str(tasa),str(seg),str(tid)],cwd=AQUI,stdout=subprocess.PIPE,text=True); assert pub.stdout.readline().strip()=="lista"
        T0=time.perf_counter(); LIM=seg-1; c0=cpu_seconds(p.pid); tok=create_access_token("admin")
        async def todas(): return await asyncio.gather(*[mesa(ms[i::4],tok,1,i*.25+.5) for i in range(4)])
        rs=asyncio.run(todas()); el=time.perf_counter()-T0; c1=cpu_seconds(p.pid)
        t=sorted(x for r in rs for x in r[0]); f=[x for r in rs for x in r[1]]; q=lambda x: round(1000*t[min(len(t)-1,int(len(t)*x))])
        o={"variante":nombre,"paginas_s":tasa,"cpu":cpu,"rounds":len(t),"fallos":f,"guardar_p50":q(.5),"guardar_p95":q(.95),"max":q(1),"cpu_usada":round((c1-c0)/el/cpu,2),"publico":json.loads(pub.communicate(timeout=60)[0]) if pub else None}
        print(json.dumps(o,ensure_ascii=False),flush=True); open(AQUI+"/r.jsonl","a").write(json.dumps(o,ensure_ascii=False)+"\n")
    finally:
        if pub: pub.kill()
        if b: os.killpg(b.pid,signal.SIGTERM); b.wait()
        p.kill(); p.wait(); time.sleep(.2)
        try: g.rmdir()
        except Exception: pass
for a in sys.argv[1:]:
    n,r=a.rsplit(":",1); corre(n,float(r))
