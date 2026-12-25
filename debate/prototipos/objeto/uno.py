from comun import *
p=objeto()
try:
    x,r=sembrar(); print(r, {k:len(v) for k,v in x.items()})
    H=token(); m=next(m for m in x["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"] and m["area_id"] and not any(s["match_id"]==m["id"] for s in x["round_scores"]))
    for n in (1,1,2,3):
        r=httpx.post(f"{OBJ}/api/v1/matches/{m['id']}/rounds",json={"round_number":n,"red_points":9,"blue_points":3},headers=H); print(r.status_code,r.text,r.elapsed)
    print(httpx.post(f"{OBJ}/api/v1/matches/{m['id']}/rounds",json={"round_number":1,"red_points":9,"blue_points":3}).status_code)
    print(httpx.get(f"{OBJ}/api/v1/tournaments/5/summary").text[:200]); print(httpx.get(f"{OBJ}/api/v1/tournaments/5/live").text[:900])
    print(httpx.get(f"{OBJ}/api/v1/tournaments/5/_marca").text)
finally: para(p)
