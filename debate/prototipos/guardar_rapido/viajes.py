from com import *; import random, threading
# 1) igualdad: mismas acciones contra los dos
base("tkd_c1"); base("tkd_c2"); a=sirve("tkd_c1",9400,pb=5433,cpu=0); b=sirve("tkd_c2",9401,"--pocos",pb=5433,cpu=0)
try:
    A=httpx.Client(base_url="http://127.0.0.1:9400/api/v1",headers=H,timeout=30); B=httpx.Client(base_url="http://127.0.0.1:9401/api/v1",headers=H,timeout=30)
    ids=[r[0] for r in ej("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id in (4,5)","tkd_c1")]+[999999]
    rng=random.Random(3); dif=0; cod={}; n=0; sig={}
    for i in range(1500):
        m=rng.choice(ids); k=rng.random()
        if k<.9: c=("post",f"/matches/{m}/rounds",{"round_number":sig.get(m,1) if rng.random()<.9 else rng.randint(1,4),"red_points":rng.randint(0,6),"blue_points":rng.randint(0,6)})
        else:
            g=A.get(f"/matches/{m}").json(); c=("post",f"/matches/{m}/forfeit",{"athlete_id":g.get("athlete_red_id") or 1})
        x=A.request(c[0],c[1],json=c[2]); y=B.request(c[0],c[1],json=c[2]); n+=1; cod[x.status_code]=cod.get(x.status_code,0)+1
        if x.status_code==201 and k<.9: sig[m]=c[2]["round_number"]+1
        if (x.status_code,x.json())!=(y.status_code,y.json()):
            q=[{k:v for k,v in z.json().items() if k!="finished_at"} if x.status_code<300 else z.text for z in (x,y)]
            if q[0]!=q[1]: dif+=1; print(c,x.text[:200],y.text[:200])
    q="select m.id,m.status::text,winner_id,athlete_red_id,athlete_blue_id,win_method::text from matches m order by 1"; r="select match_id,round_number,red_points,blue_points,round_winner_id,recorded_by from round_scores order by 1,2"
    print("acciones",n,cod,"distintas",dif,"; filas iguales",ej(q,"tkd_c1")==ej(q,"tkd_c2"),ej(r,"tkd_c1")==ej(r,"tkd_c2"))
    pares={}
    for m,*_ in ej(LISTOS,"tkd_c2")[:40]:
        o=[]; t=[threading.Thread(target=lambda: o.append(httpx.post(f"http://127.0.0.1:9401/api/v1/matches/{m}/rounds",headers=H,json={"round_number":1,"red_points":5,"blue_points":1}).status_code)) for _ in range(2)]
        [z.start() for z in t]; [z.join() for z in t]; o=tuple(sorted(o)); pares[o]=pares.get(o,0)+1
    print("dos celulares a la vez:",pares)
finally: a.kill(); b.kill(); a.wait(); b.wait()
