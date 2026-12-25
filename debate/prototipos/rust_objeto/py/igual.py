import sys, json, httpx, os
sys.path[:0]=["/home/claude/taekwondo-tournament-manager"]
from app.auth import create_access_token
import sqlalchemy as sa
H={"Authorization":f"Bearer {create_access_token('admin')}"}
py=httpx.Client(base_url="http://127.0.0.1:9560/api/v1",headers=H,timeout=60); cf=httpx.Client(base_url="http://127.0.0.1:9550",headers=H,timeout=60)
with sa.create_engine("postgresql+psycopg://taekwondo:taekwondo@localhost:5433/tkd_r").connect() as c: cats=list(c.scalars(sa.text("select category_id from brackets where category_id is not null order by 1")))
paths=["/registrations"]+[f"/registrations?tournament_id={t}" for t in range(1,6)]+[f"/categories?tournament_id={t}{x}" for t in range(1,6) for x in ("","&has_registrants=true")]+[f"/categories/{i}/bracket" for i in cats]+["/categories/999999/bracket"]
def norm(v,where=""):
    if isinstance(v,dict):
        v={k:norm(x,k) for k,x in v.items()}
        if "matches" in v: v["matches"].sort(key=lambda m:m["id"])
        return v
    if isinstance(v,list): return [norm(x) for x in v]
    return v
diff=0
for base in ("/objeto","/d1"):
    bad={}; paths=[p for p in paths if "bracket" in p] if len(sys.argv)>1 else paths
    for p in paths:
        a,b=py.get(p),cf.get(base+p); x,y=norm(a.json()),norm(b.json() if b.headers.get("content-type","").startswith("application/json") else b.text)
        if a.status_code!=b.status_code or x!=y: bad[p]=(a.status_code,b.status_code,x,y)
    print(base,len(paths),"rutas,",len(bad),"distintas")
    for p,(s,t,x,y) in list(bad.items())[:3]:
        if isinstance(x,list): x,y=next(((i,j) for i,j in zip(x,y) if i!=j),(len(x),len(y)))
        if isinstance(x,dict) and isinstance(y,dict):
            print(p,s,t,{k:(x.get(k),y.get(k)) for k in {*x,*y} if x.get(k,"-")!=y.get(k,"-") and k!="matches"}); 
            if "matches" in x and "matches" in y: print({k:(m.get(k,"-"),n.get(k,"-")) for m,n in zip(x["matches"],y["matches"]) for k in {*m,*n} if m.get(k,"-")!=n.get(k,"-")})
        else: print(p,s,t,str(x)[:300],str(y)[:300])
