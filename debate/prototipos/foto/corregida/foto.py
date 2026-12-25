import asyncio, hashlib, re, threading, time, datetime
import anyio
from fastapi import Response
from sqlalchemy import select, event, text
from sqlalchemy.orm import selectinload, Session
from app.database import SessionLocal, engine
from app.models import Tournament, Category, Bracket, Match, Registration, Athlete, Club, Area
from app.schemas.categories import CategoryRead
from app.schemas.matches import BracketRead
from app.schemas.tournaments import TournamentRead
from app.services import live_board, results
from app.services.categories import CATEGORY_READ_OPTIONS
from app.services.weigh_in import DISQUALIFIED_STATUSES
from app.services.access import is_hidden_from_public
from pydantic import TypeAdapter

CATS, BRS = TypeAdapter(list[CategoryRead]), TypeAdapter(list[BracketRead])
POD = TypeAdapter(list)
_once = {}
_load = results.load_categories
results.load_categories = lambda db, t: _once.get(id(db)) or _load(db, t)
STATS = {"fotos": 0, "ms": [], "sql": 0, "bytes": 0}

@event.listens_for(engine, "before_cursor_execute")
def _count(*a): STATS["sql"] += 1

class Foto:
    pass

SNAP = "select pg_current_snapshot()::text"
def build(tid):
    old = fotos.get(tid)
    if old:
        with SessionLocal() as db:
            seen = db.scalar(text(SNAP))
        if seen == old.version:
            old.born = time.monotonic(); STATS["iguales"] = STATS.get("iguales", 0) + 1
            return old
    started = time.thread_time(); wall = time.perf_counter()
    f = Foto(); f.born = time.monotonic(); f.version = None
    with SessionLocal() as db:
        db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        f.version = db.scalar(text(SNAP))
        t = db.get(Tournament, tid)
        if t is None or is_hidden_from_public(t):
            f.parts = None; return f
        todas = _once[id(db)] = _load(db, t)
        cats = [c for c in todas if c.registrations]
        brs = db.scalars(select(Bracket).where(Bracket.tournament_id == tid).options(selectinload(Bracket.matches).selectinload(Match.round_scores)).order_by(Bracket.id)).all()
        reads = [BracketRead.model_validate(b) for b in brs]
        ids = {i for b in reads for m in b.matches for i in (m.athlete_red_id, m.athlete_blue_id) if i}
        names = dict(db.execute(select(Athlete.id, Athlete.name).where(Athlete.id.in_(ids))).all())
        dq = set(db.execute(select(Registration.category_id, Registration.athlete_id).join(Category).where(Category.tournament_id == tid, Registration.weigh_in_status.in_(DISQUALIFIED_STATUSES))).all())
        for b in reads:
            for m in b.matches:
                m.athlete_red_name, m.athlete_blue_name, m.winner_name = names.get(m.athlete_red_id), names.get(m.athlete_blue_id), names.get(m.winner_id)
                m.athlete_red_disqualified = (b.category_id, m.athlete_red_id) in dq
                m.athlete_blue_disqualified = (b.category_id, m.athlete_blue_id) in dq
        p = {"/tournaments/%d" % tid: TournamentRead.model_validate(t).model_dump_json().encode()}
        p["/categories?tournament_id=%d&has_registrants=true" % tid] = CATS.dump_json(CATS.validate_python(cats, from_attributes=True))
        for b in reads:
            p[("/categories/%d/bracket" % b.category_id) if b.category_id else ("/exhibition-brackets/%d" % b.id)] = b.model_dump_json().encode()
        exh = [b for b in reads if b.category_id is None]
        p["/tournaments/%d/exhibition-brackets" % tid] = BRS.dump_json(exh)
        if t.stored_status.name in ("IN_PROGRESS", "FINISHED"):
            p["/tournaments/%d/podiums" % tid] = POD.dump_json(results.list_podiums(db, t))
            p["/tournaments/%d/ranking" % tid] = POD.dump_json(results.club_ranking(db, t))
        _once.pop(id(db), None)
        g = lambda k: p.get("/tournaments/%d%s" % (tid, k), b"null")
        body = b'{"tournament":' + g("") + b',"categories":' + p["/categories?tournament_id=%d&has_registrants=true" % tid] + b',"brackets":' + BRS.dump_json(reads) + b',"podiums":' + g("/podiums") + b',"ranking":' + g("/ranking") + b'}'
        resumen = b'[' + b','.join(b'{"category_id":%d,"pending":%d,"matches":%d}' % (b.category_id, sum(m.status.value == "pending" for m in b.matches), len(b.matches)) for b in reads if b.category_id) + b']'
        p["/tournaments/%d/publication" % tid] = body
        p["/tournaments/%d/publication/summary" % tid] = b'{"tournament":' + g("") + b',"categories":' + p["/categories?tournament_id=%d&has_registrants=true" % tid] + b',"progress":' + resumen + b'}'
        f.parts = p
        f.etag = {k: '"%s"' % hashlib.sha1(v).hexdigest() for k, v in p.items()}
    STATS["fotos"] += 1; STATS["ms"].append((round((time.thread_time() - started) * 1000, 1), round((time.perf_counter() - wall) * 1000, 1))); STATS["bytes"] = len(body)
    return f

fotos, building, owner = {}, {}, {}
SPACING = 1.0

async def foto(tid):
    while True:
        f = fotos.get(tid)
        if f and time.monotonic() - f.born < SPACING:
            return f
        task = building.get(tid)
        if task is None:
            task = building[tid] = asyncio.ensure_future(anyio.to_thread.run_sync(build, tid))
            def done(x, tid=tid):
                building.pop(tid, None)
                if not x.exception():
                    fotos[tid] = x.result()
                    for k in x.result().parts or ():
                        owner[k] = tid
            task.add_done_callback(done)
        return await asyncio.shield(task)

TID = re.compile(r"/tournaments/(\d+)|tournament_id=(\d+)")

async def try_serve(scope, receive, send):
    """True si la foto respondió"""
    if scope["method"] != "GET" or not scope["path"].startswith("/api/v1/"):
        return False
    if any(k == b"authorization" for k, _ in scope["headers"]):
        return False
    q = scope["query_string"].decode()
    key = scope["path"][7:] + ("?" + q if q else "")
    m = TID.search(key)
    tid = int(m.group(1) or m.group(2)) if m else owner.get(key)
    if tid is None or "/live" in key:
        return False
    f = await foto(tid)
    if f.parts is None or key not in f.parts:
        return False
    head = dict(scope["headers"])
    if f.etag[key].encode() == head.get(b"if-none-match"):
        r = Response(status_code=304, headers={"ETag": f.etag[key]})
    else:
        r = Response(f.parts[key], media_type="application/json", headers={"ETag": f.etag[key], "Cache-Control": "no-cache"})
    await r(scope, receive, send)
    return True
