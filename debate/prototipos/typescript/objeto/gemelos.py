import sys,json,httpx,random,collections,time,jwt,os
def mk(s,team): n=int(time.time()); return {"Authorization":"Bearer "+jwt.encode({"sub":s,"iat":n,"exp":n+3600,**({"team":True} if team else {})},os.environ["SECRET_KEY"],algorithm="HS256")}
W=[mk("admin",False),mk("mesa1",True),mk("insp",True),mk("nadie",True),{}]
a,b=[httpx.Client(base_url=f"http://127.0.0.1:{p}/objeto",timeout=60) for p in (9552,9553)]
H=W[0]; bad=[]; codes=collections.Counter(); rng=random.Random(int(sys.argv[1]))
def cmp(p):
    x,y=a.get(p,headers=H),b.get(p,headers=H)
    if (x.status_code,x.text)!=(y.status_code,y.text): bad.append((p,x.text[:150],y.text[:150]))
    return y
cats=[k["id"] for t in range(1,6) for k in b.get(f"/categories?tournament_id={t}").json()]
paths=["/registrations"]+[f"/registrations?tournament_id={t}" for t in range(1,6)]+[f"/categories?tournament_id={t}{x}" for t in range(1,6) for x in ("","&has_registrants=true")]+[f"/categories/{i}/bracket" for i in cats if b.get(f"/categories/{i}/bracket").status_code==200]+["/categories/999999/bracket"]
for p in paths: cmp(p)
print("lecturas",len(paths),"distintas",len(bad)); bad.clear()
mine=[k["id"] for k in b.get("/categories?tournament_id=5&has_registrants=true").json() if k["has_bracket"]]
n=0; allm=[]; st={}
def load(k):
    st[k]=b.get(f"/categories/{k}/bracket").json()["matches"]
for k in mine: load(k)
allm=[m["id"] for k in mine for m in st[k]]
while n<1500:
    r=[(k,m) for k in mine for m in st[k] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"]]
    if not r: break
    k,m=rng.choice(r); mid,c=m["id"],len(m["round_scores"])+1
    if rng.random()<.1: mid=rng.choice(allm)
    if rng.random()<.07: c=rng.randint(-1,5)
    body={"round_number":c,"red_points":rng.randint(0,12),"blue_points":rng.randint(0,12)}
    if rng.random()<.08: body[rng.choice(list(body))]=rng.choice(["x",None,1.5,"3",10**12,True,[]])
    if rng.random()<.03: body.pop(rng.choice(list(body)))
    if rng.random()<.02: mid=99999
    h=rng.choices(W,[60,30,3,3,3])[0]; x,y=[z.post(f"/matches/{mid}/rounds",json=body,headers=h) for z in (a,b)]; n+=1; codes[y.status_code]+=1
    if (x.status_code,x.json() if x.status_code!=500 else x.text)!=(y.status_code,y.json() if y.status_code!=500 else y.text): bad.append((mid,body,x.status_code,x.text[:300],y.status_code,y.text[:300]))
    for q in mine:
        if mid in [z["id"] for z in st[q]]: load(q)
print("partida",n,dict(codes),"distintos",len(bad)); [print("  ",z) for z in bad[:4]]
d=0;tot=0
for t in ("matches","round_scores","version_torneo","registrations"):
    x,y=[z.get(f"/volcar/{t}").json() for z in (a,b)]; tot+=len(y); d+=abs(len(x)-len(y))
    for i,j in zip(x,y):
        g=lambda r:[("fecha" if isinstance(v,str) and v.startswith("2026-12-25T2") else v) for v in r]
        if g(i)!=g(j): d+=1; d<4 and print(t,i,j)
print("filas",tot,"distintas",d)
