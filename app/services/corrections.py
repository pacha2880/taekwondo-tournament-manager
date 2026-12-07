"""Corregir un combate ya cargado, con bitácora (tabla «Corregir un combate» de la 0.12.0 en docs/BACKLOG.md).

Solo admin, con el torneo `in_progress` (`finish` cierra las correcciones) y hasta `correction_window_minutes` después
del `finished_at` del combate. «El combate siguiente ya se peleó» = tiene rounds o no está `pending` (DECISIONS
2026-12-04). Bloquea el torneo y después el combate, como la 0.10.1. Hace flush, no commit: lo hace quien llama.
"""

from sqlalchemy.orm import Session

from app.models import Match, MatchCorrection
from app.schemas import MatchCorrectionCreate


def correct_match(db: Session, match: Match, correction: MatchCorrectionCreate, corrected_by: str) -> MatchCorrection:
    """Reemplaza el resultado entero del combate y anota en la bitácora el de justo antes.

    Se corrige un `finished` o un `walkover` con `forfeited_athlete_id` (retiro o descalificación de la mesa). 409 si
    no es ninguno de los dos (`walkover` automático, `bye`, `no_contest`, `pending`), si pasó el plazo o no tiene
    `finished_at`, o si cambia el ganador y el combate siguiente ya se peleó. 422 si los rounds no cuadran con
    `win_method` (ver la tabla); con `withdrawal` o `disqualification`, también si los rounds ya le dan `rounds_to_win`
    a un lado que no es `winner_id`. Si cambia el ganador, el nuevo ocupa su lugar en el combate siguiente con la marca
    de inspección de ese lado en `false`. `finished_at` no cambia.
    """
    raise NotImplementedError
