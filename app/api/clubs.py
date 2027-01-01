from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_CLUBS, errors
from app.auth import ADMIN_ONLY
from app.database import commit_and_refresh, get_db
from app.models import Club
from app.schemas.base import Int4
from app.schemas.clubs import ClubCreate, ClubRead, ClubUpdate
from app.services import clubs
from app.services.access import get_or_404

router = APIRouter(prefix="/api/v1/clubs", tags=[TAG_CLUBS])


@router.post(
    "",
    response_model=ClubRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Crear un club",
    description="Crea un club. El nombre debe ser único: `Tigres`, `tigres` y `TÍGRES` son el mismo. Requiere token.",
    responses=errors({409: "Ya existe un club con ese nombre."}, auth=True),
)
def create_club(payload: ClubCreate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, clubs.create_club(db, payload))


@router.get(
    "",
    response_model=list[ClubRead],
    summary="Listar clubes",
    description="Devuelve todos los clubes ordenados por nombre. Es público.",
    responses=errors(),
)
def list_clubs(db: Session = Depends(get_db)):
    return clubs.list_clubs(db)


@router.get(
    "/{club_id}",
    response_model=ClubRead,
    summary="Obtener un club",
    description="Devuelve un club por su id. Es público.",
    responses=errors({404: "El club no existe."}),
)
def get_club(club_id: Int4, db: Session = Depends(get_db)):
    return get_or_404(db, Club, club_id)


@router.patch(
    "/{club_id}",
    response_model=ClubRead,
    dependencies=ADMIN_ONLY,
    summary="Actualizar un club",
    description="Modifica el nombre del club, que debe seguir siendo único (ver la creación). Puede cambiar las mayúsculas o las tildes del suyo. Requiere token.",
    responses=errors({404: "El club no existe.", 409: "Ya existe otro club con ese nombre."}, auth=True),
)
def update_club(club_id: Int4, payload: ClubUpdate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, clubs.update_club(db, club_id, payload))
