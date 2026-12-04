"""Áreas, área de cada categoría y cola de cada área (carril de la cola de la 0.11.0). Endpoints por hacer."""

from fastapi import APIRouter

from app.api_docs import TAG_AREAS

router = APIRouter(prefix="/api/v1", tags=[TAG_AREAS])
