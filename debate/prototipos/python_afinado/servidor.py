import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("CLOSING_EMAILS_WATCHER", "off")
os.environ.setdefault("SECRET_KEY", "medida-local-solo-para-la-prueba-0123456789")

import uvicorn  # noqa: E402
from fastapi import Depends, HTTPException, Response  # noqa: E402
from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.orm import Session, joinedload, selectinload  # noqa: E402

from app.database import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Athlete, Bracket, Category, Match, Registration  # noqa: E402
from app.schemas.matches import BracketRead  # noqa: E402
from app.schemas.registrations import RegistrationRead  # noqa: E402
from app.services.access import get_visible_or_404  # noqa: E402
from app.services.brackets import read_bracket  # noqa: E402
from app.services.categories import CATEGORY_READ_OPTIONS  # noqa: E402

QUERIES = {
    name.strip(): sql.replace("$1", ":a").replace("$2", ":b").replace("::text", "")
    for name, sql in (part.split("\n", 1) for part in Path(__file__).parent.parent.joinpath("consultas.sql").read_text().split("-- ")[1:])
}
QUERIES = {
    name: sql.replace("lower(c.discipline)", "lower(cast(c.discipline as text))").replace("lower(c.gender)", "lower(cast(c.gender as text))")
    .replace("lower(m.status)", "lower(cast(m.status as text))").replace("lower(m.phase)", "lower(cast(m.phase as text))")
    .replace("lower(m.win_method)", "lower(cast(m.win_method as text))").replace("lower(a.gender)", "lower(cast(a.gender as text))")
    .replace("lower(a.grade)", "lower(cast(a.grade as text))").replace("lower(r.weigh_in_status)", "lower(cast(r.weigh_in_status as text))")
    for name, sql in QUERIES.items()
}


@app.get("/orm/categories/{category_id}/bracket", response_model=BracketRead)
def bracket_with_eager_loading(category_id: int, db: Session = Depends(get_db)):
    get_visible_or_404(db, Category, category_id, False)
    bracket = db.scalar(
        select(Bracket).where(Bracket.category_id == category_id).options(selectinload(Bracket.matches).selectinload(Match.round_scores))
    )
    if bracket is None:
        raise HTTPException(404, "Esta categoría todavía no tiene una llave")
    return read_bracket(db, bracket)


@app.get("/orm/registrations", response_model=list[RegistrationRead])
def registrations_with_eager_loading(tournament_id: int, db: Session = Depends(get_db)):
    query = (
        select(Registration)
        .options(selectinload(Registration.category).options(*CATEGORY_READ_OPTIONS), joinedload(Registration.athlete).joinedload(Athlete.club))
        .join(Registration.category)
        .where(Category.tournament_id == tournament_id)
        .order_by(Registration.id)
    )
    return db.scalars(query).all()


def rows(db: Session, name: str, **params) -> list[dict]:
    return [dict(row) for row in db.execute(text(QUERIES[name]), params).mappings()]


def as_json(value) -> Response:
    return Response(json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=lambda v: v.isoformat()), media_type="application/json")


def utc(moment: datetime | None) -> str | None:
    return moment.isoformat() + "Z" if moment else None


@app.get("/sql/categories")
def categories_without_orm(tournament_id: int, has_registrants: bool = False, db: Session = Depends(get_db)):
    return as_json(rows(db, "categorias", a=tournament_id, b=has_registrants))


@app.get("/sql/categories/{category_id}/bracket")
def bracket_without_orm(category_id: int, db: Session = Depends(get_db)):
    found = rows(db, "llave", a=category_id)
    if not found:
        raise HTTPException(404, "Esta categoría todavía no tiene una llave")
    [bracket] = found
    scores = defaultdict(list)
    for score in rows(db, "rounds", a=bracket["id"]):
        scores[score["match_id"]].append(score)
    bracket["matches"] = [
        {**m, "finished_at": utc(m["finished_at"]), "round_scores": scores[m["id"]], "in_combat": m["status"] == "pending" and bool(scores[m["id"]])}
        for m in rows(db, "combates", a=bracket["id"], b=category_id)
    ]
    return as_json(bracket)


@app.get("/sql/tournaments/{tournament_id}/summary")
def tournament_page_in_one_request(tournament_id: int, db: Session = Depends(get_db)):
    return as_json(rows(db, "resumen", a=tournament_id))


ATHLETE_FIELDS = ("ci", "birth_date", "gender", "grade", "weight_kg", "height_cm", "club_id", "account_id")
REGISTRATION_FIELDS = ("id", "athlete_id", "category_id", "weigh_in_status", "poomsae_absence", "first_weight_kg", "second_weight_kg", "registered_by_account_id")


@app.get("/sql/registrations")
def registrations_without_orm(tournament_id: int, db: Session = Depends(get_db)):
    categories = {c["id"]: c for c in rows(db, "categorias", a=tournament_id, b=True)}
    return as_json([
        {
            **{field: r[field] for field in REGISTRATION_FIELDS},
            "athlete": {**{f: r[f] for f in ATHLETE_FIELDS}, "id": r["athlete_id"], "name": r["athlete_name"], "club": {"id": r["club_id"], "name": r["club_name"]}},
            "category": categories[r["category_id"]],
        }
        for r in rows(db, "inscripciones", a=tournament_id)
    ])


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
