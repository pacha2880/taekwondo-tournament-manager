import subprocess,sys,httpx,time,os
sys.path.insert(0,'/tmp/a-3')
from http_medida import wait_until_up, cpu_seconds
import statistics
U="http://127.0.0.1:9311"
from app.auth import create_access_token
A={"Authorization":"Bearer "+create_access_token("admin")}
def srv(*f):
    e={**os.environ,"DATABASE_URL":"postgresql+psycopg://taekwondo:taekwondo@localhost:%s/tkd"%os.environ.get("PB","5433")}
    p=subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto","9311",*f],env=e); wait_until_up(U); return p
def med(path,h={},n=25,pid=0):
    httpx.get(U+path,headers=h,timeout=60)
    with httpx.Client(base_url=U,headers=h,timeout=60) as c:
        t=[];c0=cpu_seconds(pid)
        for _ in range(n):
            a=time.perf_counter(); r=c.get(path); t.append(time.perf_counter()-a)
        return round(statistics.median(t)*1000,1), round((cpu_seconds(pid)-c0)/n*1000,1), r
import sqlalchemy as sa
db=sa.create_engine(os.environ["DATABASE_URL"]).connect()
cur=db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'")); pes=db.scalar(sa.text("select id from tournaments where name='Copa en pesaje'"))
big=db.scalar(sa.text("select category_id from brackets where tournament_id=:t order by size desc,id limit 1"),{"t":cur})
paths=[(f"/api/v1/registrations?tournament_id={cur}",A),(f"/api/v1/categories/{big}/bracket",{}),(f"/api/v1/categories?tournament_id={cur}&has_registrants=true",{}),(f"/api/v1/tournaments/{cur}/podiums",{}),(f"/api/v1/categories/{big}/registrants",{})]
antes={}; d=(lambda r: r)
def orden(j):
    if isinstance(j,dict) and "matches" in j: j["matches"].sort(key=lambda m:m["id"])
    return j
for f in ([],["--avance","--juntas"]):
    p=srv(*f)
    try:
        for path,h in paths+([(f"/api/v1/tournaments/{cur}/progress",{}),(f"/api/v1/tournaments/{pes}/progress",{})] if f else []):
            m,c,r=med(path,h,pid=p.pid,n=10 if "registrations" in path else 25); assert r.status_code==200,r.text
            print(f, path, "p50",m,"ms cpu",c,"ms KB",round(len(r.content)/1024,1),"" if not f or path not in antes else "igual:%s"%(antes[path]==orden(r.json())))
            antes.setdefault(path,orden(r.json()))
        if f:
            ok=0
            for t in (cur,pes):
                prog={x["category_id"]:x for x in httpx.get(U+f"/api/v1/tournaments/{t}/progress").json()}
                cs=httpx.get(U+f"/api/v1/categories?tournament_id={t}&has_registrants=true").json(); assert {c["id"] for c in cs}==set(prog)
                for c in cs:
                    x=prog[c["id"]]
                    assert x["registrants"]==len(httpx.get(U+f"/api/v1/categories/{c['id']}/registrants").json())
                    if c["has_bracket"]:
                        ms=httpx.get(U+f"/api/v1/categories/{c['id']}/bracket").json()["matches"]
                        assert (x["matches"],x["pending_matches"],x["athletes"])==(sum(m["status"] not in("bye","walkover","no_contest") for m in ms),sum(m["status"]=="pending" for m in ms),len({a for m in ms for a in(m["athlete_red_id"],m["athlete_blue_id"]) if a}))
                    else: assert x["matches"] is None
                    ok+=1
            print("progress = lo que hoy calcula el frontend en",ok,"categorías")
            abiertas=db.scalar(sa.text("select id from tournaments where status='DRAFT' limit 1")); print("sin token inexistente:",httpx.get(U+"/api/v1/tournaments/99999/progress").status_code)
    finally: p.kill(); p.wait()
