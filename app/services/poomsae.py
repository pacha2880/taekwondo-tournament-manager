from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import (
    Athlete,
    Category,
    Discipline,
    PoomsaeAbsence,
    PoomsaeScore,
    PoomsaeScoreCorrection,
    Registration,
    TournamentStatus,
)
from app.schemas import PoomsaeRankingEntryRead
from app.services.tournament_access import lock_tournament_or_404, require_tournament_status

TIED_SCORE = "Otro competidor de la categoría ya tiene ese puntaje: cargá el del desempate"


def _lock_poomsae_registration(db: Session, registration_id: int) -> Registration:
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


def _same_score(a: float, b: float) -> bool:
    return round(a, 4) == round(b, 4)


def _reject_tied_score(db: Session, registration: Registration, score: float) -> None:
    others = db.scalars(
        select(PoomsaeScore.score)
        .join(Registration, PoomsaeScore.registration_id == Registration.id)
        .where(Registration.category_id == registration.category_id, Registration.id != registration.id)
    ).all()
    if any(_same_score(score, other) for other in others):
        raise HTTPException(status_code=422, detail=TIED_SCORE)


def record_poomsae_score(db: Session, registration_id: int, score: float, username: str) -> PoomsaeScore:
    registration = _lock_poomsae_registration(db, registration_id)
    _require_in_progress(registration, "El puntaje de poomsae solo se carga con el torneo en curso")
    already_recorded = registration.poomsae_score
    if already_recorded and _same_score(already_recorded.score, score):
        return already_recorded
    if already_recorded:
        raise HTTPException(status_code=409, detail="El competidor ya tiene puntaje: lo corrige el admin")
    if registration.poomsae_absence:
        raise HTTPException(status_code=409, detail="El competidor está marcado ausente: quitá la marca para cargarle puntaje")
    _reject_tied_score(db, registration, score)
    registration.poomsae_score = PoomsaeScore(score=score, recorded_by=username, recorded_at=_now())
    db.flush()
    return registration.poomsae_score


def mark_poomsae_absence(db: Session, registration_id: int, reason: PoomsaeAbsence) -> Registration:
    registration = _lock_poomsae_registration(db, registration_id)
    _require_in_progress(registration, "El ausente de poomsae solo se marca con el torneo en curso")
    if registration.poomsae_score:
        raise HTTPException(status_code=409, detail="El competidor ya tiene puntaje: el admin lo corrige a nulo primero")
    registration.poomsae_absence = reason
    db.flush()
    return registration


def clear_poomsae_absence(db: Session, registration_id: int) -> None:
    registration = _lock_poomsae_registration(db, registration_id)
    _require_in_progress(registration, "El ausente de poomsae solo se quita con el torneo en curso")
    if registration.poomsae_absence is None:
        raise HTTPException(status_code=409, detail="El competidor no está marcado ausente")
    registration.poomsae_absence = None
    db.flush()


def correct_poomsae_score(db: Session, registration_id: int, score: float | None, username: str) -> Registration:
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
    missing = db.scalars(
        select(Category)
        .join(Registration)
        .outerjoin(PoomsaeScore)
        .where(
            Category.tournament_id == tournament_id,
            Category.discipline == Discipline.POOMSAE,
            PoomsaeScore.id.is_(None),
            Registration.poomsae_absence.is_(None),
        )
        .distinct()
        .order_by(Category.id)
    ).all()
    if missing:
        names = ", ".join(category.name for category in missing)
        raise HTTPException(status_code=409, detail=f"Faltan puntajes de poomsae en: {names}")


def _ranked(registrations: list[Registration]) -> list[Registration]:
    scored = sorted((r for r in registrations if r.poomsae_score), key=lambda r: -r.poomsae_score.score)
    unscored = [r for r in registrations if not r.poomsae_score]
    return scored + [r for r in unscored if not r.poomsae_absence] + [r for r in unscored if r.poomsae_absence]


def poomsae_ranking(db: Session, category: Category) -> list[PoomsaeRankingEntryRead]:
    registrations = db.scalars(
        select(Registration).join(Athlete).where(Registration.category_id == category.id).order_by(Athlete.name, Athlete.id)
    ).all()
    return [
        PoomsaeRankingEntryRead(
            registration_id=r.id,
            athlete_id=r.athlete_id,
            name=r.athlete.name,
            club_name=r.athlete.club.name,
            score=r.poomsae_score.score if r.poomsae_score else None,
            place=place if r.poomsae_score else None,
            absence=r.poomsae_absence,
        )
        for place, r in enumerate(_ranked(list(registrations)), start=1)
    ]


def poomsae_places(category: Category) -> dict[int, int | None]:
    return {r.id: place if r.poomsae_score else None for place, r in enumerate(_ranked(category.registrations), start=1)}


def _only_competitor_medals(registration: Registration, group) -> tuple[int | None, int | None, int | None]:
    if not registration.poomsae_score:
        return None, None, None
    score = registration.poomsae_score.score
    athlete_id = registration.athlete_id
    if group.poomsae_min_gold is None or score >= group.poomsae_min_gold:
        return athlete_id, None, None
    if group.poomsae_min_silver is None or score >= group.poomsae_min_silver:
        return None, athlete_id, None
    if group.poomsae_min_bronze is None or score >= group.poomsae_min_bronze:
        return None, None, athlete_id
    return None, None, None


def poomsae_medals(category: Category) -> tuple[int | None, int | None, int | None]:
    if len(category.registrations) == 1:
        return _only_competitor_medals(category.registrations[0], category.grade_group)
    podium = [r.athlete_id for r in _ranked(category.registrations)[:3] if r.poomsae_score]
    return tuple(podium + [None] * (3 - len(podium)))
