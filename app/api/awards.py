"""Premiación y datos del acta (carril de premiación de la 0.12.0)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.lifecycle import require_results_known
from app.api.tournaments import get_tournament_or_404, lock_tournament_or_404
from app.api_docs import TAG_AWARDS, errors
from app.auth import AWARDS, CONTROL_TABLE_OR_AWARDS, require_awards
from app.database import get_db
from app.models import Category, Registration
from app.schemas import AwardPlaceRead, Int4, ScoresheetRead
from app.services.awards import category_places, category_scoresheet, competitor_places, set_award_delivered

router = APIRouter(prefix="/api/v1", tags=[TAG_AWARDS])

REGISTRATION_NOT_FOUND = "Inscripción no encontrada"


def _award_row(db: Session, registration: Registration) -> AwardPlaceRead:
    return next(row for row in category_places(db, registration.category) if row.registration_id == registration.id)


def _set_award(db: Session, registration_id: int, delivered: bool, by: str) -> AwardPlaceRead:
    registration = db.get(Registration, registration_id)
    if not registration:
        raise HTTPException(status_code=404, detail=REGISTRATION_NOT_FOUND)
    tournament = lock_tournament_or_404(db, registration.category.tournament_id)
    # Se vuelve a leer con el torneo ya bloqueado: mientras esperaba, otro request pudo marcarla o borrarla.
    registration = db.get(Registration, registration_id, populate_existing=True)
    if not registration:
        raise HTTPException(status_code=404, detail=REGISTRATION_NOT_FOUND)
    require_results_known(tournament)
    set_award_delivered(db, registration, delivered, by)
    row = _award_row(db, registration)
    db.commit()
    return row


@router.get(
    "/tournaments/{tournament_id}/awards",
    response_model=list[AwardPlaceRead],
    dependencies=AWARDS,
    summary="Premiación: el lugar de cada competidor",
    description="Una fila por inscripción de cada categoría, ordenadas por categoría (como `GET /categories`) y por lugar; "
    "los que todavía no tienen lugar, al final. `place_min` y `place_max` son el lugar o el rango en que quedó al ser "
    "eliminado (1, 2, 3, 4, 5–8, 9–16…); son nulos mientras sigue compitiendo, si quedó descalificado en el pesaje y en "
    "Festival. Los lugares 1 a 3 son los del podio. Las llaves de exhibición no aparecen. Trae si ya se entregó lo suyo "
    "(`award_delivered`, con la hora en UTC y quién lo marcó), pero no qué se entrega: lo decide la persona. Nunca trae "
    "CI, fecha de nacimiento ni peso. Solo con el torneo en curso o finalizado. Requiere token con el rol de premiación (`awards`) o admin.",
    responses=errors({404: "El torneo no existe.", 409: "El torneo todavía no empezó."}, auth=True),
)
def list_awards(tournament_id: Int4, db: Session = Depends(get_db)):
    tournament = get_tournament_or_404(db, tournament_id)
    require_results_known(tournament)
    return competitor_places(db, tournament)


@router.put(
    "/registrations/{registration_id}/award",
    response_model=AwardPlaceRead,
    summary="Marcar que recibió su premio",
    description="Marca como entregado lo que le tocaba al competidor (medalla o certificado), con la hora del servidor y "
    "el usuario que lo marcó. Repetirlo no cambia nada. 409 si todavía no tiene lugar (sigue compitiendo o quedó "
    "descalificado en el pesaje), salvo en Festival, donde todos reciben; y 409 si el torneo no está en curso ni "
    "finalizado. Requiere token con el rol de premiación (`awards`) o admin.",
    responses=errors(
        {404: "La inscripción no existe.", 409: "El torneo no empezó, o el competidor todavía no tiene lugar."}, auth=True
    ),
)
def mark_award_delivered(registration_id: Int4, username: str = Depends(require_awards), db: Session = Depends(get_db)):
    return _set_award(db, registration_id, True, username)


@router.delete(
    "/registrations/{registration_id}/award",
    response_model=AwardPlaceRead,
    summary="Desmarcar la entrega de un premio",
    description="Vuelve a no entregado (un error de la mesa): borra la hora y quién lo marcó. Solo con el torneo en curso "
    "o finalizado. Requiere token con el rol de premiación (`awards`) o admin.",
    responses=errors({404: "La inscripción no existe.", 409: "El torneo todavía no empezó."}, auth=True),
    dependencies=AWARDS,
)
def unmark_award_delivered(registration_id: Int4, db: Session = Depends(get_db)):
    return _set_award(db, registration_id, False, "")


@router.get(
    "/categories/{category_id}/scoresheet",
    response_model=ScoresheetRead,
    dependencies=CONTROL_TABLE_OR_AWARDS,
    summary="Datos para el acta de una categoría",
    description="Lo que el frontend imprime en el acta: torneo (nombre, fecha y lugar), categoría, área, cada combate por "
    "ronda y posición con sus dos lados (nombre y club), rounds con puntos, ganador, motivo de la victoria, atleta que se "
    "retiró y hora de fin, y al final el lugar de cada inscrito, como en la premiación. Sin llave (un solo inscrito o "
    "Festival) trae `matches` vacío. Nunca trae CI, fecha de nacimiento ni peso. 409 si el torneo no empezó. Requiere token con el rol de mesa de control (`control_table`), de premiación (`awards`) o admin.",
    responses=errors({404: "La categoría no existe.", 409: "El torneo todavía no empezó."}, auth=True),
)
def get_scoresheet(category_id: Int4, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    require_results_known(category.tournament)
    return category_scoresheet(db, category)
