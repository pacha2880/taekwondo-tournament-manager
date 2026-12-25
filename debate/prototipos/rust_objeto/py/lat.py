import sys, os, time, statistics as st, httpx, json, jwt
key=os.environ["SECRET_KEY"]; n=int(time.time()); H={"Authorization":"Bearer "+jwt.encode({"sub":"admin","iat":n,"exp":n+3600},key,algorithm="HS256")}
name,url,cont=sys.argv[1],sys.argv[2],sys.argv[3:]
def cpu():
    t=0
    for p in cont:
        f=open(f"/proc/{p}/stat").read().rsplit(")",1)[1].split(); t+=int(f[11])+int(f[12])
    return t*10
c=httpx.Client(base_url=url,headers=H,timeout=60)
def run(label,f,k):
    a=[]; c0=cpu()
    for i in range(k):
        t=time.perf_counter(); r=f(i); a.append((time.perf_counter()-t)*1000); assert r.status_code<300,(r.status_code,r.text)
    a.sort(); print(f"{name:26} {label:28} n={k:4} p50 {a[k//2]:7.1f} p95 {a[int(k*.95)]:7.1f} ms" + (f"  CPU {(cpu()-c0)/k:6.2f} ms/pedido" if cont else ""))
cats=[x["id"] for x in c.get("/categories?tournament_id=5&has_registrants=true").json() if x["has_bracket"]]
big=max(((len(b["matches"]),k) for k in cats for b in [c.get(f"/categories/{k}/bracket").json()]))[1]
if "956" not in url: run("nada",lambda i:c.get("/../nada"),200)
k=20 if "956" in url else 200
run("categorías con inscritos",lambda i:c.get("/categories?tournament_id=5&has_registrants=true"),k*3)
run("la llave más grande",lambda i:c.get(f"/categories/{big}/bracket"),k*3)
run("inscripciones del torneo",lambda i:c.get("/registrations?tournament_id=5"),k)
t=time.perf_counter()
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(12) as ex: list(ex.map(lambda k:c.get(f"/categories/{k}/bracket").content,cats))
print(f"{name:26} las {len(cats)} llaves de la página, de a 12: {(time.perf_counter()-t)*1000:.0f} ms")
todo=[]
for k in cats:
    for m in c.get(f"/categories/{k}/bracket").json()["matches"]:
        if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"]: todo+= [(m["id"],r) for r in range(len(m["round_scores"])+1,3)]
run("guardar un round",lambda i:c.post(f"/matches/{todo[i][0]}/rounds",json={"round_number":todo[i][1],"red_points":7,"blue_points":2}),len(todo))
