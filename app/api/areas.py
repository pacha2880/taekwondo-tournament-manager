from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.lifecycle import require_areas_editable, require_tournament_status
from app.api.tournaments import get_tournament_or_404
from app.api_docs import TAG_AREAS, errors
from app.auth import ADMIN_ONLY
from app.database import get_db
from app.models import Area, Bracket, Match, TournamentStatus
from app.schemas import AreaCreate, AreaQueueUpdate, AreaRead, AreaUpdate, Int4, MatchRead
from app.services.brackets import match_reads

router = APIRouter(prefix="/api/v1", tags=[TAG_AREAS], dependencies=ADMIN_ONLY)

_EDITABLE = "Las áreas se cambian hasta que el torneo termina (409 con el torneo finalizado)."


def _get_area_or_404(db: Session, area_id: int) -> Area:
    area = db.get(Area, area_id)
    if not area:
        raise HTTPException(status_code=404, detail="Área no encontrada")
    return area


def _require_unique_name(db: Session, tournament_id: int, name: str, area_id: int | None = None) -> None:
    taken = db.scalar(select(Area.id).where(Area.tournament_id == tournament_id, Area.name == name, Area.id != area_id))
    if taken:
        raise HTTPException(status_code=409, detail="Ya hay un área con ese nombre en el torneo")


@router.post(
    "/tournaments/{tournament_id}/areas",
    response_model=AreaRead,
    status_code=201,
    summary="Crear un área de competición",
    description="Crea un área (tatami) con su nombre y el color con que se muestra en la pantalla pública. "
    f"{_EDITABLE} Las áreas de un torneo se ven en `GET /tournaments/{{id}}/live`. Requiere token.",
    responses=errors({404: "El torneo no existe.", 409: "Ya hay un área con ese nombre o el torneo está finalizado."}, auth=True),
)
def create_area(tournament_id: Int4, payload: AreaCreate, db: Session = Depends(get_db)):
    tournament = get_tournament_or_404(db, tournament_id)
    require_areas_editable(tournament)
    _require_unique_name(db, tournament.id, payload.name)
    area = Area(tournament_id=tournament.id, name=payload.name, color=payload.color)
    db.add(area)
    db.commit()
    db.refresh(area)
    return area


@router.patch(
    "/areas/{area_id}",
    response_model=AreaRead,
    summary="Editar un área de competición",
    description=f"Cambia el nombre o el color de un área; lo que no se envía no cambia. {_EDITABLE} Requiere token.",
    responses=errors({404: "El área no existe.", 409: "Ya hay un área con ese nombre o el torneo está finalizado."}, auth=True),
)
def update_area(area_id: Int4, payload: AreaUpdate, db: Session = Depends(get_db)):
    area = _get_area_or_404(db, area_id)
    require_areas_editable(area.tournament)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in changes:
        _require_unique_name(db, area.tournament_id, changes["name"], area.id)
    for field, value in changes.items():
        setattr(area, field, value)
    db.commit()
    db.refresh(area)
    return area


@router.delete(
    "/areas/{area_id}",
    status_code=204,
    summary="Borrar un área de competición",
    description="Borra un área que nunca tuvo combates. Si tiene alguno asignado (también ya jugado) responde 409: un "
    f"área que dejó de funcionar se vacía pasando sus combates pendientes a otra con `PUT /areas/{{id}}/matches`. {_EDITABLE} "
    "Requiere token.",
    responses=errors({404: "El área no existe.", 409: "El área tiene combates o el torneo está finalizado."}, auth=True),
)
def delete_area(area_id: Int4, db: Session = Depends(get_db)):
    area = _get_area_or_404(db, area_id)
    require_areas_editable(area.tournament)
    if area.matches:
        raise HTTPException(status_code=409, detail="El área tiene combates asignados: no se puede borrar")
    db.delete(area)
    db.commit()
    return Response(status_code=204)


@router.put(
    "/areas/{area_id}/matches",
    response_model=list[MatchRead],
    summary="Asignar los combates de un área, en orden",
    description="Fija la cola completa del área: `match_ids` son todos sus combates en el orden en que se pelean (el "
    "admin los asigna a mano). Un combate que estaba en otra área pasa a esta; uno que estaba en esta y no viene queda "
    "sin área. Para mover un combate de área alcanza con mandar la cola nueva del área de destino; para reordenar, la "
    "misma cola en otro orden. Un combate en curso (con marcador en vivo) no se puede sacar de su área ni mover (409: "
    "primero `DELETE /matches/{id}/live`). Los combates tienen que ser del torneo del área y no repetirse (422). Solo "
    "con el torneo en curso: antes no hay llaves. Devuelve la cola del área, en orden. Requiere token.",
    responses=errors(
        {404: "El área no existe.", 409: "El torneo no está en curso o la cola saca o mueve un combate en curso."},
        auth=True,
    ),
)
def set_area_matches(area_id: Int4, payload: AreaQueueUpdate, db: Session = Depends(get_db)):
    area = _get_area_or_404(db, area_id)
    require_tournament_status(
        area.tournament, TournamentStatus.IN_PROGRESS, "Los combates se asignan a las áreas con el torneo en curso"
    )
    wanted = {
        match.id: match
        for match in db.scalars(
            select(Match)
            .join(Bracket)
            .where(Match.id.in_(payload.match_ids), Bracket.tournament_id == area.tournament_id)
        )
    }
    foreign = [match_id for match_id in payload.match_ids if match_id not in wanted]
    if foreign:
        ids = ", ".join(str(match_id) for match_id in foreign)
        raise HTTPException(status_code=422, detail=f"Estos combates no son de este torneo: {ids}")
    removed = [match for match in area.matches if match.id not in wanted]
    moved = [match for match in wanted.values() if match.area_id not in (None, area.id)]
    live = [match.id for match in removed + moved if match.is_live]
    if live:
        ids = ", ".join(str(match_id) for match_id in live)
        raise HTTPException(
            status_code=409, detail=f"El combate {ids} está en curso: sacalo del vivo antes de moverlo de área"
        )
    for match in removed:
        match.area_id = match.area_order = None
    for order, match_id in enumerate(payload.match_ids, start=1):
        wanted[match_id].area_id = area.id
        wanted[match_id].area_order = order
    db.commit()
    queue = [wanted[match_id] for match_id in payload.match_ids]
    return match_reads(db, queue, MatchRead)
