import atexit
import collections
import traceback
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.orm import Session

from app import models

APP = str(Path(models.__file__).parent)
WATCHED = (models.Match, models.RoundScore, models.Registration, models.Bracket, models.Category, models.Area, models.Tournament)
locked, unlocked = collections.Counter(), collections.Counter()


@event.listens_for(Session, "do_orm_execute")
def remember_the_lock(state):
    if getattr(state.statement, "_for_update_arg", None) is None:
        return
    if any(d.get("entity") is models.Tournament for d in getattr(state.statement, "column_descriptions", [])):
        state.session.info["locked"] = True


@event.listens_for(Session, "after_commit")
def forget_after_commit(session):
    session.info.pop("locked", None)


@event.listens_for(Session, "after_rollback")
def forget_after_rollback(session):
    session.info.pop("locked", None)


@event.listens_for(Session, "before_flush")
def count_the_write(session, context, instances):
    written = [*session.new, *(o for o in session.dirty if session.is_modified(o)), *session.deleted]
    kinds = sorted({type(o).__name__ for o in written if isinstance(o, WATCHED)})
    frames = [f for f in traceback.extract_stack() if f.filename.startswith(APP)]
    if kinds and frames:
        endpoint = next((f.name for f in frames if "/api/" in f.filename), frames[0].name)
        (locked if session.info.get("locked") else unlocked)[f"{endpoint} [{', '.join(kinds)}]"] += 1


@atexit.register
def report():
    print(f"\nescrituras con el torneo bloqueado: {sum(locked.values())}; sin bloquear:")
    for place, times in unlocked.most_common():
        print(f"  {place}: {times}")
