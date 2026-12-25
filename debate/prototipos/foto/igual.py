import httpx, sys, json, time
tid=int(sys.argv[1]); A,B="http://127.0.0.1:9110","http://127.0.0.1:9111"
a,b=httpx.Client(base_url=A+"/api/v1",timeout=60),httpx.Client(base_url=B+"/api/v1",timeout=60)
def norm(x):
    if isinstance(x,dict):
        x={k:norm(v) for k,v in x.items()}
        if "matches" in x and x["matches"] and isinstance(x["matches"],list): x["matches"]=sorted(x["matches"],key=lambda m:m["id"])
        return x
    if isinstance(x,list): return [norm(i) for i in x]
    return x
b.get(f"/tournaments/{tid}")
cats=a.get(f"/categories?tournament_id={tid}&has_registrants=true").json()
paths=[f"/tournaments/{tid}",f"/categories?tournament_id={tid}&has_registrants=true",f"/tournaments/{tid}/podiums",f"/tournaments/{tid}/ranking",f"/tournaments/{tid}/exhibition-brackets"]+[f"/categories/{c['id']}/bracket" for c in cats if c["has_bracket"]]
bad=0
for p in paths:
    x,y=a.get(p),b.get(p)
    if norm(x.json())!=norm(y.json()) or "etag" not in y.headers: bad+=1; print("DISTINTO",p,x.text[:200],y.text[:200])
print(len(paths),"rutas",bad,"distintas")
print(httpx.get(B+"/stats").json())
for k in ("publication","publication/summary"):
    r=b.get(f"/tournaments/{tid}/{k}"); print(k,r.status_code,len(r.content), "304:",b.get(f"/tournaments/{tid}/{k}",headers={"If-None-Match":r.headers["etag"]}).status_code)
import gzip; print("gz",len(gzip.compress(b.get(f"/tournaments/{tid}/publication").content)), len(gzip.compress(b.get(f"/tournaments/{tid}/publication/summary").content)))
