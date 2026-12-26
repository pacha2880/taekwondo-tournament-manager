"""Pedidos simultáneos. Mismo round dos veces; y las dos semifinales de una llave a la vez."""
import sys, json, httpx, threading, collections, subprocess
sys.path[:0]=["/home/claude/taekwondo-tournament-manager"]
from app.auth import create_access_token
H={"Authorization":f"Bearer {create_access_token('admin')}"}
CF="http://127.0.0.1:9552"; base=sys.argv[1]; extra=sys.argv[2] if len(sys.argv)>2 else ""
c=httpx.Client(base_url=CF,headers=H,timeout=60)
ds=[httpx.Client(base_url=CF,headers=H,timeout=60) for _ in range(2)]
for d in ds: d.get("/nada")
def both(a,b):
    gate=threading.Barrier(2); out=[None,None]
    def go(i,x): gate.wait(); out[i]=ds[i].post(f"{base}/matches/{x[0]}/rounds{extra}",json=x[1])
    ts=[threading.Thread(target=go,args=(i,x)) for i,x in enumerate((a,b))]; [t.start() for t in ts]; [t.join() for t in ts]; return out
cats=[k["id"] for k in c.get(f"{base}/categories?tournament_id=5&has_registrants=true").json() if k["has_bracket"]]
same=collections.Counter(); tries=collections.Counter(); pairs=0; lost=0; semis=0
bracket=lambda k: c.get(f"{base}/categories/{k}/bracket").json()
for k in cats:
    b=bracket(k)
    if b["size"]<4: continue
    for _ in range(40):
        by={}; ms=bracket(k)["matches"]
        for m in ms:
            if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"]: by.setdefault(m["next_match_id"],[]).append(m)
        two=next((v for v in by.values() if len(v)==2),None)
        if not two: break
        two.sort(key=lambda m:len(m["round_scores"]))
        if len(two[0]["round_scores"])<len(two[1]["round_scores"]): c.post(f"{base}/matches/{two[0]['id']}/rounds",json={"round_number":len(two[0]["round_scores"])+1,"red_points":9,"blue_points":1}); continue
        r=both(*[(m["id"],{"round_number":len(m["round_scores"])+1,"red_points":9,"blue_points":1}) for m in two])
        for x in r: tries[x.headers.get("x-intentos","-")]+=1
        after={m["id"]:m for m in bracket(k)["matches"]}
        if all(after[m["id"]]["status"]=="finished" for m in two):
            semis+=1; nxt=after[two[0]["next_match_id"]]
            if not(nxt["athlete_red_id"] and nxt["athlete_blue_id"]): lost+=1; print("  ganador perdido en el combate",nxt["id"],[x.status_code for x in r])
for k in cats:
    b=bracket(k); ready=[m for m in b["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"]]
    if ready and pairs<60:
        m=ready[0]; body={"round_number":len(m["round_scores"])+1,"red_points":7,"blue_points":3}
        r=both((m["id"],body),(m["id"],body)); pairs+=1; same[tuple(sorted(x.status_code for x in r))]+=1
        for x in r: tries[x.headers.get("x-intentos","-")]+=1
        assert len([s for z in bracket(k)["matches"] if z["id"]==m["id"] for s in z["round_scores"]])==body["round_number"]
print(base,extra,"mismo round dos veces:",pairs,dict(same),"| dos orígenes a la vez:",semis,"finales con un ganador perdido:",lost,"| intentos:",dict(tries))
