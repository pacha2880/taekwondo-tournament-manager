from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.categories import REGISTRANTS_NOT_PUBLIC_YET, get_visible_category_or_404
from app.api.lifecycle import registrants_are_public
from app.api_docs import TAG_CATEGORIES, TAG_REGISTRATIONS, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request, require_api_admin, require_control_table
from app.database import get_db
from app.models import PoomsaeScoreCorrection, Registration
from app.schemas import (
    Int4,
    PoomsaeAbsenceCreate,
    PoomsaeAbsenceRead,
    PoomsaeRankingEntryRead,
    PoomsaeScoreCorrectionCreate,
    PoomsaeScoreCorrectionRead,
    PoomsaeScoreCreate,
    PoomsaeScoreRead,
)
from app.services.poomsae import (
    clear_poomsae_absence,
    correct_poomsae_score,
    mark_poomsae_absence,
    poomsae_ranking,
    record_poomsae_score,
)

router = APIRouter(prefix="/api/v1")


def _score_read(registration: Registration) -> PoomsaeScoreRead:
    score = registration.poomsae_score
    return PoomsaeScoreRead(
        registration_id=registration.id,
        score=score.score,
        recorded_by=score.recorded_by,
        recorded_at=score.recorded_at,
        corrections=registration.poomsae_score_corrections,
    )


@router.put(
    "/registrations/{registration_id}/poomsae-score",
    tags=[TAG_REGISTRATIONS],
    response_model=PoomsaeScoreRead,
    summary="Cargar el puntaje de poomsae de un competidor",
    description="Carga el puntaje final (de 0 a 10, hasta 4 decimales) de una inscripción de poomsae, una sola vez y solo con "
    "el torneo en curso. Rol mesa de control o admin. Un puntaje igual al de otro competidor de la categoría es 422: "
    "la mesa carga el que salió del desempate. Reenviar el mismo puntaje responde 200 con lo ya cargado, sin cambiar "
    "nada (un reintento de la mesa es seguro). Si el competidor ya tiene otro puntaje, 409: lo corrige el admin con "
    "`POST .../poomsae-score/corrections`. Requiere token.",
    responses=errors(
        {404: "La inscripción no existe.", 409: "El torneo no está en curso o el competidor ya tiene otro puntaje."}, auth=True
    ),
)
def record_score(
    registration_id: Int4,
    payload: PoomsaeScoreCreate,
    db: Session = Depends(get_db),
    username: str = Depends(require_control_table),
):
    score = record_poomsae_score(db, registration_id, payload.score, username)
    db.commit()
    return _score_read(score.registration)


@router.put(
    "/registrations/{registration_id}/poomsae-absence",
    tags=[TAG_REGISTRATIONS],
    response_model=PoomsaeAbsenceRead,
    summary="Marcar a un competidor de poomsae como ausente",
    description="Marca que el competidor no se presentó (`no_show`) o se retiró (`withdrawn`), para que `finish` no espere su "
    "puntaje. Rol mesa de control o admin, solo con el torneo en curso. Marcar de nuevo cambia el motivo. Si ya tiene "
    "puntaje, 409: el admin lo corrige a nulo primero. Un ausente no recibe puntaje (409), queda al final de la "
    "clasificación sin lugar ni medalla, y se le quita la marca con `DELETE`. Una inscripción de combate responde 422. "
    "Requiere token.",
    responses=errors(
        {404: "La inscripción no existe.", 409: "El torneo no está en curso o el competidor ya tiene puntaje."}, auth=True
    ),
)
def mark_absence(
    registration_id: Int4,
    payload: PoomsaeAbsenceCreate,
    db: Session = Depends(get_db),
    username: str = Depends(require_control_table),
):
    registration = mark_poomsae_absence(db, registration_id, payload.reason)
    db.commit()
    return PoomsaeAbsenceRead(registration_id=registration.id, reason=registration.poomsae_absence)


@router.delete(
    "/registrations/{registration_id}/poomsae-absence",
    tags=[TAG_REGISTRATIONS],
    status_code=204,
    summary="Quitar la marca de ausente de un competidor de poomsae",
    description="Vuelve a competir al competidor marcado ausente: se le puede cargar puntaje. Rol mesa de control o admin, "
    "solo con el torneo en curso. Sin marca también responde 204: un reintento no falla. Una inscripción de combate "
    "responde 422. Requiere token.",
    responses=errors(
        {404: "La inscripción no existe.", 409: "El torneo no está en curso."}, auth=True
    ),
)
def clear_absence(
    registration_id: Int4,
    db: Session = Depends(get_db),
    username: str = Depends(require_control_table),
):
    clear_poomsae_absence(db, registration_id)
    db.commit()


@router.post(
    "/registrations/{registration_id}/poomsae-score/corrections",
    tags=[TAG_REGISTRATIONS],
    response_model=PoomsaeScoreRead,
    summary="Corregir el puntaje de poomsae de un competidor",
    description="Solo el admin. Reemplaza el puntaje y anota en la bitácora quién, cuándo y el puntaje de justo antes. "
    "`score` `null` lo borra (lo cargado al competidor equivocado; responde 204 sin cuerpo) y la mesa lo puede volver a cargar. "
    "Solo con el torneo en curso y hasta `correction_window_minutes` después de la carga original (`recorded_at`); "
    "pasado el plazo, 409. Un puntaje igual al de otro competidor de la categoría es 422. Requiere token.",
    responses=errors(
        {
            404: "La inscripción no existe.",
            409: "El torneo no está en curso, el competidor no tiene puntaje o pasó el plazo.",
        },
        auth=True,
    ),
)
def create_poomsae_score_correction(
    registration_id: Int4,
    payload: PoomsaeScoreCorrectionCreate,
    db: Session = Depends(get_db),
    username: str = Depends(require_api_admin),
):
    registration = correct_poomsae_score(db, registration_id, payload.score, username)
    db.commit()
    if registration.poomsae_score is None:
        return Response(status_code=204)
    return _score_read(registration)


@router.get(
    "/registrations/{registration_id}/poomsae-score/corrections",
    tags=[TAG_REGISTRATIONS],
    response_model=list[PoomsaeScoreCorrectionRead],
    dependencies=ADMIN_ONLY,
    summary="Leer la bitácora de correcciones de un puntaje de poomsae",
    description="Las correcciones de la inscripción, de la más vieja a la más nueva: quién, cuándo (UTC) y el puntaje de "
    "justo antes. Sigue aunque el puntaje se haya borrado. Solo el admin. Requiere token.",
    responses=errors({404: "La inscripción no existe."}, auth=True),
)
def list_poomsae_score_corrections(registration_id: Int4, db: Session = Depends(get_db)):
    if not db.get(Registration, registration_id):
        raise HTTPException(status_code=404, detail="Inscripción no encontrada")
    return db.scalars(
        select(PoomsaeScoreCorrection)
        .where(PoomsaeScoreCorrection.registration_id == registration_id)
        .order_by(PoomsaeScoreCorrection.corrected_at, PoomsaeScoreCorrection.id)
    ).all()


@router.get(
    "/categories/{category_id}/poomsae-ranking",
    tags=[TAG_CATEGORIES],
    response_model=list[PoomsaeRankingEntryRead],
    summary="Clasificación de una categoría de poomsae",
    description="Los competidores por puntaje, de mayor a menor, con su lugar; al final los que no tienen puntaje, por "
    "nombre. Solo datos públicos: nombre y club (nunca CI, fecha de nacimiento ni peso). Se recalcula al leer. Misma "
    "visibilidad que `GET /categories/{id}/registrants`: sin token, con las inscripciones abiertas responde 403 y con el "
    "torneo en preparación (`draft`), 404. Una categoría de combate responde 422.",
    responses=errors(
        {
            403: "Sin token, las inscripciones siguen abiertas: la lista se publica al llegar al Pesaje.",
            404: "La categoría no existe (o su torneo está en preparación y no se envió token).",
        },
        auth=True,
    ),
    openapi_extra=OPTIONAL_TOKEN,
)
def get_poomsae_ranking(category_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    category = get_visible_category_or_404(db, category_id, is_admin)
    if not is_admin and not registrants_are_public(category.tournament):
        raise HTTPException(status_code=403, detail=REGISTRANTS_NOT_PUBLIC_YET)
    if not category.is_poomsae:
        raise HTTPException(status_code=422, detail="La categoría no es de poomsae")
    return poomsae_ranking(db, category)
