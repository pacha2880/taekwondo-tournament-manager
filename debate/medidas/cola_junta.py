import os, sys, time, statistics
R=str(__import__("pathlib").Path(__file__).resolve().parents[2])
sys.path.insert(0,R); sys.dont_write_bytecode=True
os.environ.update(CLOSING_EMAILS_WATCHER="off",SECRET_KEY="medida-local-solo-para-la-prueba-0123456789")
import sqlalchemy as sa
from sqlalchemy import event, select
from app.database import engine, SessionLocal
from app.models import Match, Registration, Athlete, Club, Area
from app.services import live_board as lb, queue as q
from app.services.weigh_in import DISQUALIFIED_STATUSES
n=[0]
event.listen(engine,"before_cursor_execute",lambda *a: n.__setitem__(0,n[0]+1))
with engine.connect() as c:
    t=c.scalar(sa.text("select id from tournaments where status='IN_PROGRESS' order by id desc limit 1"))
    areas=list(c.scalars(sa.text(f"select id from areas where tournament_id={t}")))
def run(f):
    ts=[];cpu=[]
    for _ in range(15):
        with SessionLocal() as db:
            n[0]=0; a=time.perf_counter(); b=time.process_time(); r=f(db); ts.append((time.perf_counter()-a)*1e3); cpu.append((time.process_time()-b)*1e3); k=n[0]
    return k, round(statistics.median(ts),1), round(statistics.median(cpu),1), r
def board(db): return lb.build_board(db,t).model_dump_json()
def queues(a): return lambda db: "".join(x.model_dump_json() for x in q.read_queue(db,a))
before=[run(board)]+[run(queues(a)) for a in areas]
def fill(db,matches,reads):
    ids={i for r in reads for i in (r.athlete_red_id,r.athlete_blue_id,r.winner_id) if i is not None}
    if not ids: return
    who={i:(nm,cl) for i,nm,cl in db.execute(select(Athlete.id,Athlete.name,Club.name).join(Club).where(Athlete.id.in_(ids)))}
    cats={m.bracket.category_id for m in matches}-{None}
    dq=set(db.execute(select(Registration.category_id,Registration.athlete_id).where(Registration.category_id.in_(cats),Registration.weigh_in_status.in_(DISQUALIFIED_STATUSES))).tuples())
    for m,r in zip(matches,reads):
        c=m.bracket.category_id
        r.athlete_red_name,r.athlete_red_club_name=who.get(r.athlete_red_id,(None,None))
        r.athlete_blue_name,r.athlete_blue_club_name=who.get(r.athlete_blue_id,(None,None))
        r.winner_name=who.get(r.winner_id,(None,None))[0]
        r.athlete_red_disqualified=(c,r.athlete_red_id) in dq
        r.athlete_blue_disqualified=(c,r.athlete_blue_id) in dq
lb._fill_athlete_details=fill
q.area_queue=lambda db,a:(db.flush(), lb.load_matches(db,select(Match).where(Match.area_id==a).order_by(Match.queue_position,Match.id)))[1]
after=[run(board)]+[run(queues(a)) for a in areas]
for name,b,a in zip(["foto"]+[f"cola {x}" for x in areas],before,after): print(name,b[:3],"->",a[:3],"mismo JSON:",b[3]==a[3])
