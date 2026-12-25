import asyncio, httpx, subprocess, sys, time, os
sys.path[:0]=["/tmp/a-2"]
from paginas import limit_cpu
from http_medida import cpu_seconds
import sqlalchemy as sa
flags, cpu, port = sys.argv[1].split(), float(sys.argv[2]), 9130
T=5
ids=[r[0] for r in sa.create_engine("postgresql+psycopg://taekwondo:taekwondo@localhost:5433/tkd").connect().execute(sa.text("select category_id from brackets where tournament_id=5 and category_id is not null order by 1"))]
def up():
    env={**os.environ,"DATABASE_URL":"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/tkd"}
    p=subprocess.Popen(["/bin/sh","-c","sleep 0.3; exec "+sys.executable+f" -W ignore servidor.py --puerto {port} "+" ".join(flags)],cwd="/tmp/a-2",env=env)
    limit_cpu(p.pid,cpu); return p
async def page(h):
    r=await h.get(f"/api/v1/categories?tournament_id={T}&has_registrants=true")
    rs=await asyncio.gather(*[h.get(f"/api/v1/categories/{c}/bracket") for c in ids], return_exceptions=True)
    return sum(not isinstance(x,Exception) and x.status_code==200 for x in rs)
async def main():
    p=up()
    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}",timeout=12,limits=httpx.Limits(max_connections=200)) as h:
        async def wait(s):
            while True:
                try:
                    if (await h.get("/health")).status_code==200: return time.perf_counter()-s
                except httpx.HTTPError: await asyncio.sleep(.02)
        s=time.perf_counter(); arr=await wait(s); a=time.perf_counter(); ok=await page(h); b=time.perf_counter()
        ok2=await page(h); c=time.perf_counter()
        n0=None
        if "--foto" in flags:
            n0=(await h.get("/stats")).json()["sql"]
            etag=(await h.get(f"/api/v1/tournaments/{T}/publication/summary")).headers["etag"]
            c0=cpu_seconds(p.pid)
            for _ in range(200): assert (await h.get(f"/api/v1/tournaments/{T}/publication/summary",headers={"If-None-Match":etag})).status_code==304
            print("304 cpu ms",(cpu_seconds(p.pid)-c0)*5,"sql extra",(await h.get("/stats")).json()["sql"]-n0)
        p.kill(); p.wait(); s=time.perf_counter(); p=up(); arr2=await wait(s)
        if "--foto" in flags:
            r=await h.get(f"/api/v1/tournaments/{T}/publication/summary",headers={"If-None-Match":etag}); print("tras matar y reiniciar: arranque",round(arr2,2),"primera foto lista",round(time.perf_counter()-s,2),r.status_code)
        print(flags,cpu,"arranque",round(arr,2),"primera pagina",round(b-a,2),ok,"de",len(ids),"| segunda",round(c-b,2),ok2)
    p.kill(); p.wait()
asyncio.run(main())
