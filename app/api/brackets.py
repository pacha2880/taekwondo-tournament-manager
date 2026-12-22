from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_BRACKETS, errors
from app.auth import OPTIONAL_TOKEN, is_admin_request
from app.database import get_db
from app.models import Category
from app.schemas.base import Int4
from app.schemas.matches import BracketRead
from app.services import brackets
from app.services.access import get_visible_or_404

router = APIRouter(prefix="/api/v1/categories", tags=[TAG_BRACKETS])


@router.get(
    "/{category_id}/bracket",
    response_model=BracketRead,
    summary="Obtener la llave de una categoría",
    description="Devuelve todos los combates de todas las rondas. Cada combate indica el combate de la siguiente ronda al que avanza su ganador (`next_match_id`). Es público, pero con el torneo en preparación (`draft`) sin token responde 404.",
    responses=errors({404: "La categoría no existe (o su torneo está en preparación y no se envió token) o todavía no tiene llave."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def get_bracket(category_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    get_visible_or_404(db, Category, category_id, is_admin)
    return brackets.read_bracket(db, brackets.bracket_of_category_or_404(db, category_id))
