"""Hora estimada de los combates, calculada al leer (tabla «Hora estimada» de la 0.11.0 en docs/BACKLOG.md)."""

from datetime import datetime

from app.models import Area, Tournament


def estimated_start_times(tournament: Tournament, area: Area) -> dict[int, datetime | None]:
    """Hora estimada de inicio (UTC, sin zona) de cada combate de la cola de `area`, por id de combate.

    Parte del `finished_at` más reciente del área (o de `tournament.matches_start_at` si no hay) y suma
    `match_duration_minutes` por cada combate no terminado que va antes en la cola. Nula si el torneo no tiene hora de
    inicio de los combates o si el combate ya terminó.
    """
    raise NotImplementedError
