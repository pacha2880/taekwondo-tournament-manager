from datetime import datetime, timedelta

from app.models import FINAL_MATCH_STATUSES, Area, MatchStatus, Tournament


def estimated_start_times(tournament: Tournament, area: Area) -> dict[int, datetime | None]:
    matches = area.matches
    if tournament.matches_start_at is None:
        return {match.id: None for match in matches}
    last_finish = max(
        (m.finished_at for m in matches if m.status in FINAL_MATCH_STATUSES and m.finished_at is not None),
        default=tournament.matches_start_at,
    )
    duration = timedelta(minutes=tournament.match_duration_minutes)
    starts: dict[int, datetime | None] = {}
    pending_or_in_combat_ahead = 0
    for match in matches:
        if match.status == MatchStatus.PENDING:
            starts[match.id] = last_finish + duration * pending_or_in_combat_ahead
            pending_or_in_combat_ahead += 1
        else:
            starts[match.id] = None
    return starts
