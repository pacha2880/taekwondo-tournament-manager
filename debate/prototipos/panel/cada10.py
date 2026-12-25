"una persona del equipo abre el panel cada 10 s; las cuatro mesas guardan una vez por segundo"
import sys; modo=sys.argv.pop(1); import real
if modo=="resumen":
    sys.argv.insert(1,"resumen"); sv=sys.argv[2:]; sys.argv=sys.argv[:2]; import panel2; pan=panel2.panel
else: pan=real.panel
from real import *
viejo=real.mesa
async def mesa(i,ms,tid,fin,cp,o):
    if i: return await viejo(i,ms,tid,fin,False,o)
    async def abre():
        async with httpx.AsyncClient(base_url=PY,timeout=40,limits=PUB) as h:
            await asyncio.sleep(3)
            while time.perf_counter()<fin-3: o["panel"].append(await pan(h,tid)); await asyncio.sleep(max(0,10-o["panel"][-1]))
    await asyncio.gather(viejo(i,ms,tid,fin,False,o),abre())
real.mesa=mesa
for _ in range(2): print(modo,end=" "); corre(["--copia","--avance","--juntas"],"mezcla",20,"cada10",30)
