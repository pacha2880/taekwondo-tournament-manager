import sys,httpx,threading,collections,time,jwt,os
n=int(time.time()); H={"Authorization":"Bearer "+jwt.encode({"sub":"admin","iat":n,"exp":n+3600},os.environ["SECRET_KEY"],algorithm="HS256")}
base=sys.argv[1]; N=8; cs=[httpx.Client(base_url="http://127.0.0.1:9550",headers=H,timeout=60) for _ in range(N)]; c=cs[0]
todo=[]
for k in [x["id"] for x in c.get(f"{base}/categories?tournament_id=5&has_registrants=true").json() if x["has_bracket"]]:
    todo+=[(m["id"],len(m["round_scores"])+1) for m in c.get(f"{base}/categories/{k}/bracket").json()["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"]][:1]
tries=collections.Counter(); codes=collections.Counter(); ms=[]
for i in range(0,len(todo)-N+1,N):
    g=threading.Barrier(N)
    def go(j,x):
        g.wait(); t=time.perf_counter(); r=cs[j].post(f"{base}/matches/{x[0]}/rounds",json={"round_number":x[1],"red_points":5,"blue_points":1}); ms.append((time.perf_counter()-t)*1000); codes[r.status_code]+=1; tries[r.headers.get("x-intentos","-")]+=1
    ts=[threading.Thread(target=go,args=(j,x)) for j,x in enumerate(todo[i:i+N])]; [t.start() for t in ts]; [t.join() for t in ts]
ms.sort(); print(base,"8 mesas a la vez:",dict(codes),"intentos",dict(sorted(tries.items())),f"p50 {ms[len(ms)//2]:.0f} máx {ms[-1]:.0f} ms")
