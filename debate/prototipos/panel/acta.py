"El podio justo después de terminar la final, con y sin la copia de A"
import asyncio,sys
from real import *
async def go(tid,ms):
    viejo=n=0; tarda=[]; rk=0
    async with httpx.AsyncClient(base_url=PY,timeout=30,limits=PUB) as h:
        parar=False
        async def publico():
            while not parar: await h.get(f"/api/v1/tournaments/{tid}/podiums"); await asyncio.sleep(2)
        t=asyncio.create_task(publico()); await asyncio.sleep(1)
        for m,cat,rn,size,red,blue in [x for x in ms if 2**x[2]==x[3]][:12]:
            for k in (1,2):
                r=await h.post(f"/api/v1/matches/{m}/rounds",headers=H,json={"round_number":k,"red_points":9,"blue_points":3})
                if r.status_code!=201: print(r.status_code,r.text); break
                res=await refresca(h,h,tid,cat); await asyncio.sleep(1.5) if k==1 else None
            fin=all(x["status"]!="pending" for x in res[1].json()["matches"]); po=next((x for x in res[4].json() if x["category_id"]==cat),None)
            if not fin or po is None: continue
            n+=1; a=time.perf_counter()
            if not po["gold"]:
                viejo+=1
                while not next(x for x in (await h.get(f"/api/v1/tournaments/{tid}/podiums")).json() if x["category_id"]==cat)["gold"]: await asyncio.sleep(.05)
                tarda.append(round(time.perf_counter()-a,2))
            await asyncio.sleep(1.7)
        parar=True; await t
    print("flags",sys.argv[1:],"finales terminadas",n,"podio sin oro en la recarga de la mesa",viejo,"segundos hasta el bueno si volviera a pedir",tarda,flush=True)
p,tid,ms=abre(sys.argv[1:])
try: asyncio.run(go(tid,ms))
finally: cierra(p)
