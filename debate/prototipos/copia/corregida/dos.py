# Dos procesos de Python detras del mismo puerto: matar uno con SIGKILL en plena carga y contar lo que nota la mesa.
import os,signal,subprocess,sys,time,httpx,sqlalchemy as sa,asyncio
from corre import base,BASE,wait_until_up,limit_cpu,create_access_token
base(); e=sa.create_engine(f"postgresql+psycopg://postgres@localhost:5433/{BASE}",poolclass=sa.pool.NullPool)
with e.connect() as d: ms=list(d.scalars(sa.text("select m.id from matches m join brackets b on b.id=m.bracket_id where b.tournament_id=5 and m.status='PENDING' and b.category_id is not null and m.athlete_red_id is not null and m.athlete_blue_id is not null and not exists (select 1 from round_scores r where r.match_id=m.id) order by m.id")))
R="/home/claude/taekwondo-tournament-manager"
env={**os.environ,"DATABASE_URL":f"postgresql+psycopg://taekwondo:taekwondo@localhost:6001/{BASE}","CLOSING_EMAILS_WATCHER":"off"}
W=sys.argv[1]
p=subprocess.Popen([sys.executable,"-W","ignore","-m","uvicorn","app.main:app","--host","127.0.0.1","--port","9312","--workers",W,"--log-level","warning"],cwd=R,env=env,start_new_session=True)
B="http://127.0.0.1:9312"; H={"Authorization":"Bearer "+create_access_token("admin")}
def hijos(): return [int(x) for x in subprocess.run(["pgrep","-P",str(p.pid)],capture_output=True,text=True).stdout.split() if "spawn_main" in open(f"/proc/{x}/cmdline").read()]
def rss(x): return next(int(l.split()[1])//1024 for l in open(f"/proc/{x}/status") if l.startswith("VmRSS"))
try:
    wait_until_up(B); time.sleep(3); conf=[]; peor=[]; caidas=0; muertes=0; reint=0
    print("trabajadores",len(hijos()),"MB",[rss(x) for x in hijos()])
    for i,m in enumerate(ms[:36]):
        if i%6==3: os.kill(hijos()[0],signal.SIGKILL); muertes+=1
        for n in (1,2):
            a=time.perf_counter()
            while True:
                try:
                    r=httpx.post(f"{B}/api/v1/matches/{m}/rounds",json={"round_number":n,"red_points":9,"blue_points":3},headers=H,timeout=10)
                    break
                except httpx.HTTPError: reint+=1; time.sleep(.05)
            peor.append(time.perf_counter()-a); conf.append((m,n,r.status_code)); time.sleep(.15)
    with e.connect() as d: guard={tuple(x) for x in d.execute(sa.text("select match_id,round_number from round_scores"))}
    print("workers",W,"muertes",muertes,"rounds",len(conf),"no 201:",[c for c in conf if c[2]!=201],"confirmados perdidos",sum((m,n) not in guard for m,n,s in conf if s==201),"reintentos",reint,"espera ms max",round(1000*max(peor)),"mediana",round(1000*sorted(peor)[len(peor)//2]))
finally: os.killpg(p.pid,signal.SIGKILL)
