import sys, real
from real import *
MODO=sys.argv[1]; RU="http://127.0.0.1:9352"
async def panel(h,tid):
    G=lambda u,**k: h.get(u,headers=H); a=time.perf_counter()
    await asyncio.gather(G(f"/api/v1/tournaments/{tid}"),G(f"/api/v1/registrations?tournament_id={tid}"))
    cs=(await G(f"/api/v1/categories?tournament_id={tid}&has_registrants=true")).json()
    if MODO=="resumen": r=await G(f"/api/v1/tournaments/{tid}/progress"); assert r.status_code==200
    else:
        r=await asyncio.gather(*[h.get(f"{RU}/sql/categories/{x['id']}/bracket",headers=H) for x in cs if x["has_bracket"]]); assert all(x.status_code==200 for x in r),r[0].text
    await asyncio.gather(G(f"/api/v1/tournaments/{tid}/exhibition-brackets"),G(f"/api/v1/tournaments/{tid}/exhibition-candidates")); return time.perf_counter()-a
real.panel=panel
if MODO=="rust":
    viejo=real.abre; ru=[]
    def abre(f):
        p,t,m=viejo(f); x=subprocess.Popen(["/home/claude/work/target/release/torneos-rust","9352"],env={**os.environ,"DATABASE_URL":f"postgres://taekwondo:taekwondo@localhost:6001/{BASE}"}); ru.append(x); wait_rust(); limit_cpu(x.pid,.5,p.pid); return p,t,m
    def wait_rust():
        for _ in range(50):
            try: httpx.get(RU+"/health",timeout=1); return
            except httpx.HTTPError: time.sleep(.1)
    real.abre=abre
for a in sys.argv[2:]:
    t,r,x=a.split(":"); print(MODO,end=" "); corre(["--copia","--avance","--juntas"],t,int(r),x)
    if MODO=="rust": ru.pop().kill()
