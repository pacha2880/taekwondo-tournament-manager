import sys,os,time,httpx,jwt
n=int(time.time()); H={"Authorization":"Bearer "+jwt.encode({"sub":"admin","iat":n,"exp":n+3600},os.environ["SECRET_KEY"],algorithm="HS256")}
name,port,pid=sys.argv[1],sys.argv[2],open(f"/tmp/r-4r/{sys.argv[1]}.pid").read().strip()
def cpu(): f=open(f"/proc/{pid}/stat").read().rsplit(")",1)[1].split(); return (int(f[11])+int(f[12]))*10
c=httpx.Client(base_url=f"http://127.0.0.1:{port}/objeto",headers=H,timeout=60)
def run(label,f,k):
    a=[]; c0=cpu()
    for i in range(k):
        t=time.perf_counter(); r=f(i); a.append((time.perf_counter()-t)*1000); assert r.status_code<300,r.text
    a.sort(); print(f"{name} {label:26} n={k:4} p50 {a[k//2]:5.2f} p95 {a[int(k*.95)]:5.2f} CPU {(cpu()-c0)/k:5.2f} ms")
cats=[x["id"] for x in c.get("/categories?tournament_id=5&has_registrants=true").json() if x["has_bracket"]]
run("nada",lambda i:c.get("/../nada"),300)
run("categorias",lambda i:c.get("/categories?tournament_id=5&has_registrants=true"),600)
run("inscripciones",lambda i:c.get("/registrations?tournament_id=5"),300)
todo=[(m["id"],r) for k in cats for m in c.get(f"/categories/{k}/bracket").json()["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"] for r in range(len(m["round_scores"])+1,3)]
run("guardar",lambda i:c.post(f"/matches/{todo[i][0]}/rounds",json={"round_number":todo[i][1],"red_points":7,"blue_points":2}),len(todo))
print(name,"memoria RSS",[l.split()[1] for l in open(f"/proc/{pid}/status") if "VmRSS" in l][0],"kB")
