import subprocess,sys,os,time,httpx,sqlalchemy as sa,asyncio,json
from corre import base,BASE,PY,wait_until_up,limit_cpu
import copia
e=sa.create_engine("postgresql+psycopg://postgres@localhost:5433/tkd",poolclass=sa.pool.NullPool)
with e.connect() as d:
    cs=list(d.scalars(sa.text("select id from categories order by id"))); ts=list(d.scalars(sa.text("select id from tournaments"))); nc=d.scalar(sa.text("select count(*) from clubs"))
print("claves publicas posibles, sin contar inventos:",len(cs)*3+len(ts)*6+nc*len(ts))
env={**os.environ,"DATABASE_URL":"postgresql+psycopg://taekwondo:taekwondo@localhost:5433/tkd","CLOSING_EMAILS_WATCHER":"off"}
def rss(p): return next(int(l.split()[1])//1024 for l in open(f"/proc/{p}/status") if l.startswith("VmRSS"))
for flags in ([],["--copia"]):
    p=subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto","9311",*flags],env=env)
    try:
        wait_until_up(PY); r0=rss(p.pid)
        async def go(paths):
            tam=0
            async with httpx.AsyncClient(base_url=PY,timeout=60) as c:
                s=asyncio.Semaphore(8)
                async def u(x):
                    async with s: return len((await c.get(x)).content)
                return sum(await asyncio.gather(*[u(x) for x in paths]))
        t=max(ts); real=[f"/api/v1/categories/{c}{s}" for c in cs[-160:] for s in ("","/bracket","/registrants")]
        n=asyncio.run(go(real)); print(flags,"arranque",r0,"MB; tras 480 rutas reales",rss(p.pid),"MB, cuerpo",n//1024,"KB",flush=True)
        # peor caso: la misma respuesta grande con una consulta inventada distinta
        n=asyncio.run(go([f"/api/v1/categories?tournament_id={t}&x={i}" for i in range(499)])); print("   tras 499 variantes inventadas de la lista de categorias",rss(p.pid),"MB, cuerpo",n//1024**2,"MB",flush=True)
        n=asyncio.run(go([f"/api/v1/categories?tournament_id={t}&x={i}" for i in range(499,1500)])); print("   tras 1000 mas",rss(p.pid),"MB",flush=True)
    finally: p.kill(); p.wait()
