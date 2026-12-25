import os, subprocess, sys, time, statistics
import httpx, sqlalchemy as sa
import mesa
from http_medida import wait_until_up
sys.path.insert(0,"/home/claude/taekwondo-tournament-manager")
from app.auth import create_access_token
C="tkd_a_dos"; mesa.fresh_copy(C)
env={**os.environ,"DATABASE_URL":f"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/{C}","CLOSING_EMAILS_WATCHER":"off"}
e=sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{C}")
with e.connect() as db:
    t=db.scalar(sa.text("select max(id) from tournaments where status='IN_PROGRESS'"))
    ms=[tuple(r) for r in db.execute(sa.text("select m.id,b.category_id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=:t and b.category_id is not null and m.status='PENDING' and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id"),{"t":t})]
e.dispose()
time.sleep(0); H={"Authorization":f"Bearer {create_access_token('admin')}"}
A,B="http://127.0.0.1:9130","http://127.0.0.1:9131"
def par(flag,n,first):
    ps=[subprocess.Popen([sys.executable,"-W","ignore","servidor.py","--puerto",str(p),flag],env=env) for p in (9130,9131)]
    try:
        for u in (A,B): wait_until_up(u)
        time.sleep(1)
        with httpx.Client(timeout=30) as h:
            ts=[]; h.get(f"{B}/api/v1/tournaments/{t}/publication").raise_for_status()
            for m,c in ms[first:first+n]:
                u=f"{B}/api/v1/categories/{c}/bracket"; h.get(u); time.sleep(.3)
                rs=h.post(f"{A}/api/v1/matches/{m}/rounds",json={"round_number":1,"red_points":9,"blue_points":3},headers=H); assert rs.status_code==201
                a=time.perf_counter()
                while time.perf_counter()-a<4:
                    x=[x for x in h.get(u).json()["matches"] if x["id"]==m][0]
                    if x["round_scores"]: ts.append(round(time.perf_counter()-a,2)); break
                    time.sleep(.03)
                else: ts.append(None)
            print(flag,"guarda en un proceso, se lee en el otro; s hasta verlo:",ts,flush=True)
            if False:
                m=ms[first+n][0]; p=lambda b:h.post(f"{A}/api/v1/matches/{m}/rounds",json=b,headers=H)
                for name,b in (("primero",(1,9,3)),("reenvío del mismo",(1,9,3)),("otro celular, otros puntos",(1,2,11)),("segundo, cierra",(2,9,3)),("reenvío del que cerró",(2,9,3))):
                    r=p(dict(zip(("round_number","red_points","blue_points"),b))); print(" ",name,r.status_code,r.text[:110])
                x=h.get(f"{B}/api/v1/tournaments/{t}/publication"); y=h.get(f"{B}/api/v1/tournaments/{t}/publication/summary"); print("KB foto",len(x.content)/1024,"resumen",len(y.content)/1024)
                import zlib; print("gzip",len(zlib.compress(x.content))/1024,len(zlib.compress(y.content))/1024)
    finally:
        for p in ps: p.kill(); p.wait()
par("--foto",3,0); par("--foto2",6,3); 
sa.create_engine(mesa.ADMIN_URL,isolation_level="AUTOCOMMIT").connect().execute(sa.text(f"drop database {C} with (force)"))
