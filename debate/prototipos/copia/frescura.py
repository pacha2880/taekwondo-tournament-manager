import asyncio, os, subprocess, sys, time, statistics, httpx, sqlalchemy as sa
from corre import base, PY, BASE, limit_cpu, wait_until_up, create_access_token
tipo,tasa,flags=sys.argv[1],sys.argv[2],sys.argv[3:]
base(); e=sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{BASE}")
with e.connect() as db:
    tid=db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
    ms=[tuple(r) for r in db.execute(sa.text("select m.id,b.category_id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and m.status='PENDING' and b.category_id is not null and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id"),{"t":tid})]
e.dispose()
px=subprocess.Popen([sys.executable,"retardo.py","--escucha","9320","--destino","5433","--ida-y-vuelta-ms","2.4"]); time.sleep(.7)
env={**os.environ,"DATABASE_URL":f"postgresql+psycopg://taekwondo:taekwondo@localhost:9320/{BASE}"}
p=subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto","9310",*flags],env=env,stderr=subprocess.DEVNULL); pub=None
async def go():
    global px
    d=[]
    async with httpx.AsyncClient(base_url=PY,timeout=30) as c:
        H={"Authorization":"Bearer "+create_access_token("admin")}
        for m,cat in ms[:14]:
            r=await c.post(f"/api/v1/matches/{m}/rounds",headers=H,json={"round_number":1,"red_points":9,"blue_points":3}); assert r.status_code==201
            a=time.perf_counter()
            while True:
                b=(await c.get(f"/api/v1/categories/{cat}/bracket")).json()
                if next(x for x in b["matches"] if x["id"]==m)["round_scores"]: break
                await asyncio.sleep(.05)
            d.append(time.perf_counter()-a); await asyncio.sleep(.5)
        print(tipo,tasa,"segundos hasta verse en la API: p50",round(statistics.median(d),2),"max",round(max(d),2),"n",len(d),flush=True)
        if tipo=="nada":
            px.kill(); px.wait(); t0=time.perf_counter(); s=[]
            while time.perf_counter()-t0<20:
                try: r=await c.get(f"/api/v1/categories/{cat}/bracket",timeout=10); s.append(r.status_code)
                except httpx.HTTPError as x: s.append(type(x).__name__)
                await asyncio.sleep(.25)
            from collections import Counter; print("base caída 20 s:",Counter(s),"otra llave sin copia:",(await c.get(f"/api/v1/categories/{ms[-1][1]}/bracket")).status_code,flush=True)
try:
    wait_until_up(PY); limit_cpu(p.pid,.5)
    if tipo!="nada":
        pub=subprocess.Popen(["node","publico.mjs",PY,tipo,tasa,"40",str(tid)],stdout=subprocess.PIPE,text=True); pub.stdout.readline(); time.sleep(3)
    asyncio.run(go())
finally:
    for x in (pub,p,px):
        if x and x.poll() is None: x.kill(); x.wait()
