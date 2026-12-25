from comun import *
copia("tkd_c_espejo"); p=directo(espejo="http://127.0.0.1:9396/"); H=token(); es=None
def ver(): return httpx.get(OBJ+"/api/v1/tournaments/5/_estado").json()["pendientes"]
try:
    x,_=sembrar(); hechos={s["match_id"] for s in x["round_scores"]}
    ms=[m["id"] for m in x["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"] and m["id"] not in hochos] if 0 else [m["id"] for m in x["matches"] if m["status"]=="pending" and m["athlete_red_id"] and m["athlete_blue_id"] and m["id"] not in hechos]
    def rounds(l): 
        t=[]
        for m in l:
            r=httpx.post(f"{OBJ}/api/v1/matches/{m}/rounds",json={"round_number":1,"red_points":9,"blue_points":3},headers=H); assert r.status_code==201; t.append(r.elapsed.total_seconds()*1000)
        return sorted(t)[len(t)//2]
    print("espejo caído: 20 rounds, p50 ms",round(rounds(ms[:20]),1),"pendientes",ver())
    es=subprocess.Popen([sys.executable,"espejo.py","tkd_c_espejo"],cwd=D); a=time.time()
    while ver(): time.sleep(.05)
    print("espejo de vuelta: al día en",round(time.time()-a,1),"s")
    e=sa.create_engine(TW+"5433/tkd_c_espejo",poolclass=sa.pool.NullPool); at=[]
    for m in ms[20:35]:
        rounds([m]); a=time.perf_counter()
        with e.connect() as c:
            while not c.scalar(sa.text("select count(*) from round_scores where match_id=:m"),{"m":m}): c.rollback(); time.sleep(.001)
        at.append(1000*(time.perf_counter()-a))
    print("atraso de la copia en Postgres, ms: p50",round(sorted(at)[7],1),"máx",round(max(at),1))
finally: p.kill(); es and es.kill()
