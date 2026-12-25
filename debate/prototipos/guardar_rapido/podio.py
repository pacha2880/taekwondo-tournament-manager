# lo que hace la página de la mesa después de guardar: 3 lecturas con token, el torneo con token y getPodiums SIN token
from com import *; import threading, asyncio
modo=sys.argv[1]; dos="dos" in sys.argv; publico="solo" not in sys.argv
base("tkd_c1"); fl=("--copia",) if modo=="copia" else ("--copiaf",) if modo=="copiaf" else ()
ps=[sirve("tkd_c1",9400,*fl)]+([sirve("tkd_c1",9401,*fl)] if dos else [])
U=["http://127.0.0.1:9400","http://127.0.0.1:9401"]; lee=U[1] if dos else U[0]; fin=threading.Event()
def mira():
    with httpx.Client(timeout=30) as c:
        while not fin.is_set():
            c.get(lee+"/api/v1/tournaments/5/podiums"); fin.wait(1.7)
if publico: threading.Thread(target=mira,daemon=True).start()
def accion(c,m,n,cat):
    a=time.perf_counter(); r=c.post(U[0]+f"/api/v1/matches/{m}/rounds",json={"round_number":n,"red_points":9,"blue_points":3}); assert r.status_code==201,r.text
    g=time.perf_counter()-a; t=[threading.Thread(target=c.get,args=(lee+x,)) for x in (f"/api/v1/categories/{cat}",f"/api/v1/categories/{cat}/bracket",f"/api/v1/registrations?category_id={cat}")]
    [x.start() for x in t]; [x.join() for x in t]; c.get(lee+"/api/v1/tournaments/5")
    j=httpx.get(lee+"/api/v1/tournaments/5/podiums",timeout=30).json(); return next(x for x in j if x["category_id"]==cat)["gold"], g, time.perf_counter()-a
try:
    time.sleep(1); viejos=0; tarda=[]; g=[]; todo=[]; fs=[r for r in ej(LISTOS,"tkd_c1") if r[2]==2][:20]
    with httpx.Client(headers=H,timeout=30) as c:
        for m,cat,_ in fs:
            accion(c,m,1,cat); time.sleep(.6); oro,x,y=accion(c,m,2,cat); a=time.perf_counter(); g.append(x); todo.append(y)
            if oro is None:
                viejos+=1
                while next(z for z in httpx.get(lee+"/api/v1/tournaments/5/podiums").json() if z["category_id"]==cat)["gold"] is None: time.sleep(.05)
                tarda.append(time.perf_counter()-a)
            time.sleep(.37)
    print(modo,"dos procesos" if dos else "un proceso","con público" if publico else "sin público",f"finales {len(fs)}, la mesa vio el podio sin campeón {viejos}; se corrige a los",[round(z,2) for z in sorted(tarda)][-3:],"s; guardar p50",round(1000*st.median(g)),"guardar y volver a ver p50",round(1000*st.median(todo)),flush=True)
finally: fin.set(); [p.kill() for p in ps]; [p.wait() for p in ps]
