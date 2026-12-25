import json, os, shutil, signal, subprocess, sys, time
R="/home/claude/taekwondo-tournament-manager"
sys.path[:0]=[R, R+"/debate/medidas"]; sys.dont_write_bytecode=True
import httpx, sqlalchemy as sa
D="/tmp/c-3"; OBJ="http://127.0.0.1:9390"; PY="http://127.0.0.1:9395"; T=5
SU="postgresql+psycopg://postgres@localhost:5433/"; TW="postgresql+psycopg://taekwondo:taekwondo@localhost:"
def copia(n):
    with sa.create_engine(SU+"postgres",isolation_level="AUTOCOMMIT").connect() as d:
        d.execute(sa.text(f"drop database if exists {n} with (force)")); d.execute(sa.text(f"create database {n} template tkd_c_molde owner taekwondo"))
def borra(n):
    with sa.create_engine(SU+"postgres",isolation_level="AUTOCOMMIT").connect() as d: d.execute(sa.text(f"drop database if exists {n} with (force)"))
def objeto(limpio=True, espejo=""):
    if limpio: shutil.rmtree(D+"/estado",ignore_errors=True)
    env={k:v for k,v in os.environ.items() if "proxy" not in k.lower()}|{"WRANGLER_SEND_METRICS":"false","CI":"1"}
    p=subprocess.Popen(["/home/claude/work/wpy/node_modules/.bin/wrangler","dev","--port","9390","--inspector-port","9391","--ip","127.0.0.1","--persist-to",D+"/estado","--var","ESPEJO:"+espejo,"--show-interactive-dev-session=false"],cwd=D+"/obj",env=env,stdout=open(D+"/wrangler.log","a"),stderr=subprocess.STDOUT,start_new_session=True)
    for _ in range(300):
        try:
            if httpx.get(OBJ+"/health",timeout=1).status_code==200: return p
        except httpx.HTTPError: pass
        time.sleep(.1)
    raise SystemExit("no arrancó: "+open(D+"/wrangler.log").read()[-3000:])
def directo(limpio=True, espejo=""):
    if limpio: shutil.rmtree(D+"/estado-directo",ignore_errors=True)
    os.makedirs(D+"/estado-directo",exist_ok=True)
    p=subprocess.Popen(["/home/claude/work/wpy/node_modules/.bin/workerd","serve",D+"/directo/c.capnp"],cwd=D,env={"ESPEJO":espejo,"PATH":os.environ["PATH"]},stdout=open(D+"/workerd.log","a"),stderr=subprocess.STDOUT,start_new_session=True)
    for _ in range(300):
        try:
            if httpx.get(OBJ+"/health",timeout=1).status_code==200: return p
        except httpx.HTTPError: pass
        time.sleep(.02)
    raise SystemExit("no arrancó: "+open(D+"/workerd.log").read()[-3000:])
def para(p):
    try: os.killpg(p.pid,signal.SIGTERM); p.wait(10)
    except Exception: os.killpg(p.pid,signal.SIGKILL)
def workerds(p):
    out=subprocess.run(["ps","-eo","pid,pgid,comm"],capture_output=True,text=True).stdout.split("\n")
    return [int(l.split()[0]) for l in out[1:] if len(l.split())>2 and int(l.split()[1]) == p.pid and l.split()[2]=="workerd"] if out else []
def filas(base="tkd_c_molde", t=T, bloque=None):
    with sa.create_engine(TW+f"5433/{base}",poolclass=sa.pool.NullPool).connect() as d:
        q=lambda s: [dict(r) for r in d.execute(sa.text(s),{"t":t}).mappings()]
        iso=lambda v: v.isoformat() if hasattr(v,"isoformat") else int(v) if isinstance(v,bool) else v
        x={"tournament":q("select id,name,lower(status::text) status,matches_start_at,match_duration_minutes from tournaments where id=:t"),
         "areas":q("select id,name,color from areas where tournament_id=:t"),
         "brackets":q("select id,category_id,name,size,generated_at from brackets where tournament_id=:t"),
         "matches":q("select m.id,bracket_id,round_number,slot,athlete_red_id,athlete_blue_id,winner_id,next_match_id,forfeited_athlete_id,lower(m.status::text) status,area_id,queue_position,lower(phase::text) phase,red_inspected,blue_inspected,finished_at,lower(win_method::text) win_method,result_recorded_by from matches m join brackets b on b.id=bracket_id where b.tournament_id=:t"),
         "round_scores":q("select r.* from round_scores r join matches m on m.id=match_id join brackets b on b.id=bracket_id where b.tournament_id=:t"),
         "people":q("select distinct a.id,a.name,c.name club from athletes a join clubs c on c.id=a.club_id join registrations r on r.athlete_id=a.id join categories k on k.id=r.category_id where k.tournament_id=:t"),
         "disqualified":q("select athlete_id,category_id from registrations r join categories k on k.id=r.category_id where k.tournament_id=:t and r.weigh_in_status in ('DISQUALIFIED','NO_SHOW')")}
        tope=d.scalar(sa.text("select coalesce(max(id),0) from round_scores"))
    from app.database import SessionLocal
    from app.models import Category; from app.database import engine
    with SessionLocal() as s: x["categories"]=[{"id":c.id,"name":c.name,"rounds_to_win":c.rounds_to_win} for c in s.query(Category).filter_by(tournament_id=t)]
    engine.dispose(); x["ajustes"]=[{"k":"round_id","v":bloque or tope}]; x["team"]=[]
    return {k:[{a:iso(b) for a,b in f.items()} for f in v] for k,v in x.items()}
def sembrar(**k):
    x=filas(**k)
    r=httpx.post(f"{OBJ}/api/v1/tournaments/{T}/_sembrar",json=x,timeout=60); assert r.status_code==200,r.text
    httpx.post(OBJ+"/_indice",json=[["m%d"%m["id"],T] for m in x["matches"]]+[["c%d"%c["id"],T] for c in x["categories"]],timeout=60).raise_for_status()
    return x,r.json()
def token():
    from app.auth import create_access_token
    return {"Authorization":"Bearer "+create_access_token("admin")}
