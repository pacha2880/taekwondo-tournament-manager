import asyncio, httpx, subprocess, sys, time, os
from paginas import limit_cpu
import sqlalchemy as sa
port=9165; eng=sa.create_engine("postgresql+psycopg://taekwondo:taekwondo@localhost:5433/tkd")
with eng.connect() as c:
    T=c.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'")); W=c.scalar(sa.text("select id from tournaments where name='Copa en pesaje' order by id desc limit 1"))
    big=c.scalar(sa.text("select category_id from brackets where tournament_id=:t order by size desc,id limit 1"),{"t":T})
async def main(flags):
    env={**os.environ,"DATABASE_URL":"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/tkd"}
    p=subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto",str(port),*flags],env=env)
    try:
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}",timeout=14,limits=httpx.Limits(max_connections=200)) as h:
            while True:
                try: await h.get("/health"); break
                except httpx.HTTPError: await asyncio.sleep(.05)
            limit_cpu(p.pid,.5)
            async def pide(paths):
                r=await asyncio.gather(*[h.get("/api/v1"+x) for x in paths],return_exceptions=True)
                return sum(getattr(x,"status_code",0)==200 for x in r), sum("etag" in getattr(x,"headers",{}) for x in r), len(r), r
            async def llave():
                return (await pide([f"/tournaments/{T}",f"/categories/{big}",f"/categories/{big}/bracket",f"/categories/{big}/registrants",f"/tournaments/{T}/podiums"]))[:3]
            async def pesaje():
                a=await pide([f"/tournaments/{W}",f"/categories?tournament_id={W}&has_registrants=true"]); cs=a[3][1].json()
                b=await pide([f"/categories/{c['id']}/registrants" for c in cs]); return tuple(x+y for x,y in zip(a[:3],b[:3]))
            for n,f in (("llave",llave),("pesaje",pesaje)):
                for k in range(3):
                    s=time.perf_counter(); r=await f(); print(flags,n,"con 200/desde la foto/pedidos",r,round(time.perf_counter()-s,2),"s",flush=True)
                    if r[0]<r[2]: break
    finally: p.kill(); p.wait()
for fl in (["--pedidos-a-la-vez","12"],["--foto","--pedidos-a-la-vez","12"],["--foto"]): asyncio.run(main(fl))
