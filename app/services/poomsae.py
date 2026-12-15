"""Poomsae: puntaje final, clasificación y medallas de una categoría (tablas de la 0.14.0 en docs/BACKLOG.md).

Esqueleto: `poomsae_medals` falla hasta que la implemente su carril. Las categorías de poomsae se generan con las de
combate, en `app/services/category_structure.py`. No se reusan `Match` ni `RoundScore`: el resultado es `PoomsaeScore`.
"""

from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import (
    Athlete,
    Category,
    Discipline,
    PoomsaeScore,
    PoomsaeScoreCorrection,
    Registration,
    TournamentStatus,
)
from app.schemas import PoomsaeRankingEntryRead
from app.services.tournament_access import lock_tournament_or_404, require_tournament_status

TIED_SCORE = "Otro competidor de la categoría ya tiene ese puntaje: cargá el del desempate"


def _lock_poomsae_registration(db: Session, registration_id: int) -> Registration:
    """Bloquea el torneo antes de revisar y relee la inscripción: mientras esperaba, otro request pudo cambiarla."""
    registration = db.get(Registration, registration_id)
    if not registration:
        raise HTTPException(status_code=404, detail="Inscripción no encontrada")
    lock_tournament_or_404(db, registration.category.tournament_id)
    registration = db.get(Registration, registration_id, populate_existing=True)
    if not registration:
        raise HTTPException(status_code=404, detail="Inscripción no encontrada")
    if not registration.category.is_poomsae:
        raise HTTPException(status_code=422, detail="La inscripción no es de poomsae")
    return registration


def _require_in_progress(registration: Registration, detail: str) -> None:
    require_tournament_status(registration.category.tournament, TournamentStatus.IN_PROGRESS, detail)


def _reject_tied_score(db: Session, registration: Registration, score: float) -> None:
    others = db.scalars(
        select(PoomsaeScore.score)
        .join(Registration, PoomsaeScore.registration_id == Registration.id)
        .where(Registration.category_id == registration.category_id, Registration.id != registration.id)
    ).all()
    if round(score, 4) in {round(other, 4) for other in others}:
        raise HTTPException(status_code=422, detail=TIED_SCORE)


def record_poomsae_score(db: Session, registration_id: int, score: float, username: str) -> PoomsaeScore:
    """Carga el puntaje de una inscripción de poomsae, una vez, y hace flush. Bloquea el torneo antes de revisar:
    inexistente `404`, torneo fuera de `in_progress` o ya con puntaje `409`, inscripción de combate o puntaje igual al
    de otro competidor de la categoría `422`."""
    registration = _lock_poomsae_registration(db, registration_id)
    _require_in_progress(registration, "El puntaje de poomsae solo se carga con el torneo en curso")
    if registration.poomsae_score:
        raise HTTPException(status_code=409, detail="El competidor ya tiene puntaje: lo corrige el admin")
    _reject_tied_score(db, registration, score)
    registration.poomsae_score = PoomsaeScore(score=score, recorded_by=username, recorded_at=_now())
    db.flush()
    return registration.poomsae_score


def correct_poomsae_score(db: Session, registration_id: int, score: float | None, username: str) -> Registration:
    """Corrige (reemplaza; `None` lo borra) el puntaje, suma la fila de la bitácora y hace flush. Solo admin, dentro
    de `correction_window_minutes` desde `recorded_at`. Bloquea el torneo antes de revisar: inexistente `404`, torneo
    fuera de `in_progress`, sin puntaje o fuera de plazo `409`, inscripción de combate o empate `422`."""
    registration = _lock_poomsae_registration(db, registration_id)
    _require_in_progress(registration, "Solo se puede corregir un puntaje con el torneo en curso")
    current = registration.poomsae_score
    if current is None:
        raise HTTPException(status_code=409, detail="El competidor no tiene puntaje que corregir")
    window = timedelta(minutes=registration.category.tournament.correction_window_minutes)
    if _now() - current.recorded_at > window:
        raise HTTPException(status_code=409, detail="Pasó el plazo para corregir este puntaje")
    if score is not None:
        _reject_tied_score(db, registration, score)
    registration.poomsae_score_corrections.append(
        PoomsaeScoreCorrection(corrected_by=username, corrected_at=_now(), previous_score=current.score)
    )
    if score is None:
        registration.poomsae_score = None
    else:
        current.score = score
    db.flush()
    return registration


def _now():
    return clock.utc_now().replace(tzinfo=None)


def require_all_poomsae_scores(db: Session, tournament_id: int) -> None:
    """`409` si alguna categoría de poomsae del torneo tiene competidores sin puntaje (lo pide `finish`)."""
    missing = db.scalars(
        select(Category)
        .join(Registration)
        .outerjoin(PoomsaeScore)
        .where(
            Category.tournament_id == tournament_id,
            Category.discipline == Discipline.POOMSAE,
            PoomsaeScore.id.is_(None),
        )
        .distinct()
        .order_by(Category.id)
    ).all()
    if missing:
        names = ", ".join(category.name for category in missing)
        raise HTTPException(status_code=409, detail=f"Faltan puntajes de poomsae en: {names}")


def poomsae_ranking(db: Session, category: Category) -> list[PoomsaeRankingEntryRead]:
    """Competidores de la categoría por puntaje, de mayor a menor, con su lugar; al final los sin puntaje, por nombre."""
    registrations = db.scalars(
        select(Registration).join(Athlete).where(Registration.category_id == category.id).order_by(Athlete.name, Athlete.id)
    ).all()
    scored = sorted((r for r in registrations if r.poomsae_score), key=lambda r: -r.poomsae_score.score)
    unscored = [r for r in registrations if not r.poomsae_score]
    return [
        PoomsaeRankingEntryRead(
            registration_id=r.id,
            athlete_id=r.athlete_id,
            name=r.athlete.name,
            club_name=r.athlete.club.name,
            score=r.poomsae_score.score if r.poomsae_score else None,
            place=place if r.poomsae_score else None,
        )
        for place, r in enumerate(scored + unscored, start=1)
    ]


def poomsae_medals(category: Category) -> tuple[int | None, int | None, int | None]:
    """Oro, plata y bronce (ids de atleta) con los puntajes cargados; el único inscrito necesita el mínimo de su grupo de
    grado para cada medalla. Las categorías tienen que venir con `registrations`, su `poomsae_score` y `grade_group`."""
    raise NotImplementedError("0.14.0: medallas de poomsae")
