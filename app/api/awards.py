from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_AWARDS, errors
from app.auth import AWARDS, CONTROL_TABLE_OR_AWARDS, require_awards
from app.database import get_db
from app.schemas.base import Int4
from app.schemas.results import AwardPlaceRead, ScoresheetRead
from app.services import awards
from app.services.access import get_tournament_with_results_or_404

router = APIRouter(prefix="/api/v1", tags=[TAG_AWARDS])


@router.get(
    "/tournaments/{tournament_id}/awards",
    response_model=list[AwardPlaceRead],
    dependencies=AWARDS,
    summary="Premiación: el lugar de cada competidor",
    description="Una fila por inscripción de cada categoría, ordenadas por categoría (como `GET /categories`) y por lugar; "
    "los que todavía no tienen lugar, al final. `place_min` y `place_max` son el lugar o el rango en que quedó al ser "
    "eliminado (1, 2, 3, 4, 5–8, 9–16…); son nulos mientras sigue compitiendo, si quedó descalificado en el pesaje y en "
    "Festival. Los lugares 1 a 3 son los del podio. Las llaves de exhibición no aparecen. En poomsae, `place_min` y `place_max` son iguales: el lugar de su medalla si la lleva y, si no, el de la clasificación; sin puntaje, o si es el único inscrito y no llegó al mínimo de ninguna medalla, nulos. Trae si ya se entregó lo suyo "
    "(`award_delivered`, con la hora en UTC y quién lo marcó), pero no qué se entrega: lo decide la persona. Nunca trae "
    "CI, fecha de nacimiento ni peso. Solo con el torneo en curso o finalizado. Requiere token con el rol de premiación (`awards`) o admin.",
    responses=errors({404: "El torneo no existe.", 409: "El torneo todavía no empezó."}, auth=True),
)
def list_awards(tournament_id: Int4, db: Session = Depends(get_db)):
    return awards.competitor_places(db, get_tournament_with_results_or_404(db, tournament_id))


@router.put(
    "/registrations/{registration_id}/award",
    response_model=AwardPlaceRead,
    summary="Marcar que recibió su premio",
    description="Marca como entregado lo que le tocaba al competidor (medalla o certificado), con la hora del servidor y "
    "el usuario que lo marcó. Repetirlo no cambia nada. 409 si todavía no tiene lugar (sigue compitiendo, quedó "
    "descalificado en el pesaje o es de poomsae y no tiene puntaje o, siendo el único inscrito, no llegó al mínimo), salvo en Festival, donde todos reciben; y 409 si el torneo no está en curso ni "
    "finalizado. Requiere token con el rol de premiación (`awards`) o admin.",
    responses=errors(
        {404: "La inscripción no existe.", 409: "El torneo no empezó, o el competidor todavía no tiene lugar."}, auth=True
    ),
)
def mark_award_delivered(registration_id: Int4, username: str = Depends(require_awards), db: Session = Depends(get_db)):
    place = awards.set_award_delivered(db, registration_id, delivered_by=username)
    db.commit()
    return place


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
    place = awards.set_award_delivered(db, registration_id, delivered_by=None)
    db.commit()
    return place


@router.get(
    "/categories/{category_id}/scoresheet",
    response_model=ScoresheetRead,
    dependencies=CONTROL_TABLE_OR_AWARDS,
    summary="Datos para el acta de una categoría",
    description="Lo que el frontend imprime en el acta: torneo (nombre, fecha y lugar), categoría, área, cada combate por "
    "ronda y posición con sus dos lados (nombre y club), rounds con puntos, ganador, motivo de la victoria, atleta que se "
    "retiró y hora de fin, y al final el lugar de cada inscrito, como en la premiación. Sin llave (un solo inscrito o "
    "Festival) trae `matches` vacío. De una categoría de poomsae responde 422: el acta es de combates. Nunca trae CI, fecha de nacimiento ni peso. 409 si el torneo no empezó. Requiere token con el rol de mesa de control (`control_table`), de premiación (`awards`) o admin.",
    responses=errors({404: "La categoría no existe.", 409: "El torneo todavía no empezó."}, auth=True),
)
def get_scoresheet(category_id: Int4, db: Session = Depends(get_db)):
    return awards.category_scoresheet(db, category_id)
