from comun import *; import random, threading
rng=random.Random(7); p=directo(); H=token(); B=OBJ+"/api/v1/tournaments/5"
try:
    x,_=sembrar(); hechos={s["match_id"] for s in x["round_scores"]}; previos=len(x["round_scores"])
    ms=[m["id"] for m in x["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"] and m["id"] not in hechos]
    conf=set(); sinresp=[]; vuelve=[]; muertes=0; sig={m:1 for m in ms}; perdidos=0; reenv={}
    while any(n<=2 for n in sig.values()) and muertes<40:
        t=threading.Timer(rng.uniform(.004,.05),lambda: os.kill(p.pid,signal.SIGKILL)); t.start(); en=None
        with httpx.Client(headers=H,timeout=5) as h:
            try:
                while True:
                    m=next((k for k,n in sig.items() if n<=2),None)
                    if m is None: break
                    en=(m,sig[m]); r=h.post(f"{OBJ}/api/v1/matches/{m}/rounds",json={"round_number":sig[m],"red_points":9,"blue_points":3})
                    if r.status_code==201: conf.add(en); sig[m]+=1
                    elif r.status_code==409 and en in sinresp: conf.add(en); sig[m]+=1; reenv["ya estaba"]=reenv.get("ya estaba",0)+1
                    else: print("raro",r.status_code,r.text); sig[m]=9
            except httpx.HTTPError: sinresp.append(en)
        t.join(); p.wait(); muertes+=1; a=time.perf_counter(); p=directo(limpio=False)
        g=httpx.get(B+"/_rounds",timeout=20); vuelve.append(time.perf_counter()-a)
        guard={(r["match_id"],r["round_number"]) for r in g.json()}; perdidos+=len(conf-guard)
    print(f"{muertes} muertes con SIGKILL; {len(conf)} rounds confirmados; perdidos {perdidos}; en el aire {len(sinresp)}, de ellos ya guardados {reenv}; repetidos {len(g.json())-len(guard)}; vuelve y responde en {1000*sorted(vuelve)[len(vuelve)//2]:.0f} ms (máx {1000*max(vuelve):.0f})")
    # solo el objeto muere, con 500 pantallas
    s=subprocess.Popen(["node","reconecta.mjs",OBJ,"500"],cwd=D,stdout=subprocess.PIPE,text=True); assert s.stdout.readline().strip()=="lista"
    for _ in range(3):
        a=time.perf_counter()
        try: httpx.post(B+"/_matar",timeout=5)
        except httpx.HTTPError: pass
        k=0
        while True:
            k+=1
            r=httpx.get(B+"/summary",timeout=5)
            if r.status_code==200: break
        print(f"objeto abortado: responde otra vez a los {1000*(time.perf_counter()-a):.0f} ms, intentos {k}"); print(s.stdout.readline().strip())
    s.kill()
    # alarma con el servidor muerto
    q=httpx.post(B+"/_alarma").json()["para"]; p.kill(); p.wait(); time.sleep(8); p=directo(limpio=False); t0=time.time()*1000; time.sleep(2)
    v=httpx.get(B+"/_estado").json(); print("alarma pedida para",q,"; servidor volvió",round(t0-q),"ms después; corrió", None if not v["alarma"] else round(v["alarma"]-t0),"ms tras volver, sin ningún pedido")
finally: p.kill()
