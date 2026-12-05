"""Usuarios del equipo del evento (carril de usuarios y roles de la 0.12.0). Endpoints por hacer."""

from fastapi import APIRouter

from app.api_docs import TAG_TEAM

router = APIRouter(prefix="/api/v1", tags=[TAG_TEAM])
