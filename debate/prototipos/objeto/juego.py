from comun import *; import random
from http_medida import wait_until_up
seed=int(sys.argv[1]); rng=random.Random(seed)
copia("tkd_c"); copia("tkd_c_espejo")
E={**os.environ,"CLOSING_EMAILS_WATCHER":"off"}
def python(base,port): 
    p=subprocess.Popen([sys.executable,"-W","ignore",R+"/debate/medidas/servidor.py","--puerto",str(port),"--pedidos-a-la-vez","12"],cwd=D,env={**E,"DATABASE_URL":TW+f"5433/{base}"}); wait_until_up(f"http://127.0.0.1:{port}"); return p
py=python("tkd_c",9395); es=subprocess.Popen([sys.executable,"espejo.py","tkd_c_espejo"],cwd=D); ob=objeto(espejo="http://127.0.0.1:9396/")
vol=None
def limpio(x):
    if isinstance(x,dict): return {k:(None if k in("finished_at","estimated_start_at") and v is None else "hora" if k in("finished_at","estimated_start_at") else limpio(v)) for k,v in x.items() if not(k=="id" and "red_points" in x)}
    if isinstance(x,list): return [limpio(v) for v in x]
    return x
try:
    x,_=sembrar(); H=token(); a=httpx.Client(base_url=PY,headers=H,timeout=30); b=httpx.Client(base_url=OBJ,headers=H,timeout=30)
    cats=[f["category_id"] for f in x["brackets"] if f["category_id"]]; dif=n=no=lect=0; ej=[]
    def cmp(ra,rb,que):
        global dif
        ja,jb=limpio(ra.json()),limpio(rb.json())
        if "/bracket" in que and "matches" in ja: ja["matches"].sort(key=lambda m:m["id"]); jb["matches"].sort(key=lambda m:m["id"])
        if (ra.status_code,ja)!=(rb.status_code,jb): dif+=1; ej.append((que,ra.status_code,ra.text[:300],rb.status_code,rb.text[:300]))
    def leer():
        global lect
        for u in [f"/api/v1/categories/{c}/bracket" for c in cats]+["/api/v1/tournaments/5/live"]: cmp(a.get(u),b.get(u),u); lect+=1
    leer(); 
    while True:
        ms=[m for ar in a.get("/api/v1/tournaments/5/live").json()["areas"] for m in ([ar["current_match"]] if ar["current_match"] else [])+ar["next_matches"]]
        listos=[m for m in ms if m["athlete_red_id"] and m["athlete_blue_id"]]
        if not listos: break
        for m in rng.sample(listos,min(6,len(listos))):
            k=rng.random(); hechos=len(m["round_scores"]); mid=m["id"] if k<.93 else rng.choice(x["matches"])["id"]
            if k>.12: u,c=f"/api/v1/matches/{mid}/rounds",{"round_number":hechos+1 if rng.random()<.9 else rng.randint(1,4),"red_points":rng.randint(0,6),"blue_points":rng.randint(0,6)}
            else: u,c=f"/api/v1/matches/{mid}/forfeit",{"athlete_id":rng.choice([m["athlete_red_id"],m["athlete_blue_id"],99]),"win_method":rng.choice(["withdrawal","disqualification"])}
            ra,rb=a.post(u,json=c),b.post(u,json=c); cmp(ra,rb,u+str(c)); n+=1; no+=ra.status_code>=400
        if rng.random()<.1: leer()
    leer(); print(f"semilla {seed}: {n} acciones ({no} rechazos), {lect} lecturas, {dif} distintas"); [print(e) for e in ej[:4]]
    if len(sys.argv)>2:
        time.sleep(1); print("estado",b.get("/api/v1/tournaments/5/_estado").text)
        p2=python("tkd_c_espejo",9397); d2=0
        with httpx.Client(base_url="http://127.0.0.1:9397",headers=H,timeout=30) as c:
            for u in [f"/api/v1/categories/{q}/bracket" for q in cats]+["/api/v1/tournaments/5/podiums","/api/v1/tournaments/5/ranking"]:
                ra,rb=a.get(u),c.get(u); q=dif; cmp(ra,rb,u); d2+=dif-q
        print("Python sobre el espejo contra Python original:",len(cats)+2,"lecturas,",d2,"distintas"); [print(e) for e in ej[-2:]] if d2 else 0
        p2.kill(); p2.wait()
finally: para(ob); py.kill(); es.kill(); py.wait(); es.wait()
