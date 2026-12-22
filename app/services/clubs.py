from collections.abc import Sequence

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import flush_or_raise_what_was_taken_meanwhile
from app.models import Club
from app.schemas.clubs import ClubCreate, ClubUpdate
from app.services.access import get_or_404


def list_clubs(db: Session) -> Sequence[Club]:
    return db.scalars(select(Club).order_by(Club.name)).all()


def _require_free_name(db: Session, name: str, own_id: int | None = None) -> None:
    if db.scalar(select(Club.id).where(Club.name == name, Club.id != own_id)) is not None:
        raise HTTPException(409, "Ya existe un club con ese nombre")


def create_club(db: Session, payload: ClubCreate) -> Club:
    _require_free_name(db, payload.name)
    club = Club(**payload.model_dump())
    db.add(club)
    flush_or_raise_what_was_taken_meanwhile(db, lambda: _require_free_name(db, payload.name))
    return club


def update_club(db: Session, club_id: int, payload: ClubUpdate) -> Club:
    club = get_or_404(db, Club, club_id)
    if payload.name is not None:
        _require_free_name(db, payload.name, club_id)
        club.name = payload.name
        flush_or_raise_what_was_taken_meanwhile(db, lambda: _require_free_name(db, payload.name, club_id))
    return club
