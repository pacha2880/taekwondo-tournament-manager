"""Lo público del día del evento: `/live`, su stream, la cola con hora estimada y «Mis combates». Endpoints por hacer."""

from fastapi import APIRouter

from app.api_docs import TAG_LIVE

router = APIRouter(prefix="/api/v1", tags=[TAG_LIVE])
