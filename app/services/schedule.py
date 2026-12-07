"""Hora estimada de los combates, calculada al leer (tabla «Hora estimada» de la 0.11.0 en docs/BACKLOG.md)."""

from datetime import datetime, timedelta

from app.models import FINAL_MATCH_STATUSES, Area, MatchStatus, Tournament


def estimated_start_times(tournament: Tournament, area: Area) -> dict[int, datetime | None]:
    """Hora estimada de inicio (UTC, sin zona) de cada combate de la cola de `area`, por id de combate.

    Parte del `finished_at` más reciente del área (o de `tournament.matches_start_at` si no hay) y suma
    `match_duration_minutes` por cada combate no terminado que va antes en la cola. Nula si el torneo no tiene hora de
    inicio de los combates o si el combate ya terminó. El combate en combate cuenta una duración entera: no hay hora
    real de inicio con la que descontarle lo ya peleado.
    """
    matches = area.matches
    if tournament.matches_start_at is None:
        return {match.id: None for match in matches}
    last_finish = max(
        (m.finished_at for m in matches if m.status in FINAL_MATCH_STATUSES and m.finished_at is not None),
        default=tournament.matches_start_at,
    )
    duration = timedelta(minutes=tournament.match_duration_minutes)
    starts: dict[int, datetime | None] = {}
    waiting = 0
    for match in matches:
        if match.status == MatchStatus.PENDING:
            starts[match.id] = last_finish + duration * waiting
            waiting += 1
        else:
            starts[match.id] = None
    return starts
