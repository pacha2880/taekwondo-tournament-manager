from comun import *; import asyncio
from http_medida import cpu_seconds, wait_until_up
from paginas import limit_cpu, CGROUP
PUB=R+"/debate/prototipos/avalancha/publico.mjs"
async def mesa(base,ms,H,espera,fin,extra=0):
    await asyncio.sleep(espera); t=[];f=[]
    async with httpx.AsyncClient(base_url=base,timeout=30,headers=H) as h:
        for m in ms:
            for n in (1,2):
                if time.perf_counter()>fin: return t,f
                a=time.perf_counter(); r=await h.post(f"/api/v1/matches/{m}/rounds",json={"round_number":n,"red_points":9,"blue_points":3})
                t.append(time.perf_counter()-a)
                if r.status_code!=201: f.append((r.status_code,r.text[:80]))
                await asyncio.sleep(max(0,1-t[-1]))
    return t,f
def corre(que,tasa,pant,cpu,seg=15):
    x=filas(); H=token(); hechos={s["match_id"] for s in x["round_scores"]}; ex={b["id"] for b in x["brackets"] if not b["category_id"]}
    ms=sorted(m["id"] for m in x["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"] and m["id"] not in hechos and m["bracket_id"] not in ex)
    pub=sse=None
    if que in("objeto","directo"):
        p=objeto() if que=="objeto" else directo(); sembrar(); pids=workerds(p); base=OBJ; tipo="solo_resumen"
        if cpu:
            for pid in pids: limit_cpu(pid,cpu,pids[0])
    else:
        copia("tkd_c"); base=PY; tipo="foto" if que=="foto" else "solo_resumen"
        serv=[R+"/debate/prototipos/avalancha/servidor_a.py","--foto"] if que=="foto" else [R+"/debate/medidas/servidor.py","--pedidos-a-la-vez","12","--con-resumen"]
        p=subprocess.Popen([sys.executable,"-W","ignore",serv[0],"--puerto","9395",*serv[1:]],cwd=R+"/debate/prototipos/avalancha" if que=="foto" else D,env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1","CLOSING_EMAILS_WATCHER":"off","DATABASE_URL":TW+"6001/tkd_c"}); wait_until_up(PY); pids=[p.pid]
        if cpu: limit_cpu(p.pid,cpu)
    try:
        for _ in range(5): httpx.get(base+"/api/v1/tournaments/5/live",timeout=30)
        if pant:
            sse=subprocess.Popen(["node","pantallas.mjs",base,str(pant),str(seg+1)],cwd=D,stdout=subprocess.PIPE,text=True); assert sse.stdout.readline().strip()=="lista"
        if tasa:
            pub=subprocess.Popen(["node",PUB,base,tipo,str(tasa),str(seg),"5"],stdout=subprocess.PIPE,text=True); assert pub.stdout.readline().strip()=="lista"
        c0=sum(map(cpu_seconds,pids)); t0=time.perf_counter()
        async def todas(): return await asyncio.gather(*[mesa(base,ms[i::4],H,i*.25+.5,t0+seg-1) for i in range(4)])
        rs=asyncio.run(todas()); el=time.perf_counter()-t0; c1=sum(map(cpu_seconds,pids))
        t=sorted(v for r in rs for v in r[0]); q=lambda k: round(1000*t[min(len(t)-1,int(len(t)*k))],1)
        o={"que":que,"paginas_s":tasa,"pantallas":pant,"cpu":cpu,"rounds":len(t),"fallos":[f for r in rs for f in r[1]],"p50":q(.5),"p95":q(.95),"max":q(1),"cpu_nucleo":round((c1-c0)/el,2),"publico":json.loads(pub.communicate(timeout=60)[0]) if pub else None,"sse":json.loads(sse.communicate(timeout=60)[0]) if sse else None}
        print(json.dumps(o),flush=True); open(D+"/carga.jsonl","a").write(json.dumps(o)+"\n")
    finally:
        for h in (pub,sse):
            if h: h.kill()
        if que in("objeto","directo"): para(p)
        else: p.kill(); p.wait()
if __name__=="__main__":
    for a in sys.argv[1:]:
        q,t,s,c=a.split(":"); corre(q,int(t),int(s),float(c)); time.sleep(1)
