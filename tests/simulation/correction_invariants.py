"""Oráculo de las correcciones, abandonos y descalificaciones de la mesa (0.12.0), como funciones puras sobre el JSON
de la API. No importa `app`: las reglas salen de la tabla «Corregir un combate» del backlog (códigos `C`).

El orden de las comprobaciones es el de la API: resultado corregible y plazo (409), cuerpo (422), combate siguiente
ya peleado (409).
"""

from datetime import datetime, timedelta, timezone

ROUNDS_TO_WIN = 2


def _sides(match: dict) -> list[int]:
    return [a for a in (match["athlete_red_id"], match["athlete_blue_id"]) if a is not None]


def is_correctable(match: dict) -> bool:
    return match["status"] == "finished" or (match["status"] == "walkover" and match["forfeited_athlete_id"] is not None)


def within_window(match: dict, now: datetime, window_minutes: int) -> bool:
    finished_at = match["finished_at"]
    if finished_at is None:
        return False
    moment = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
    moment = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    return now - moment <= timedelta(minutes=window_minutes)


def expected_winner(match: dict, body: dict) -> int | None:
    """El ganador que debe resultar, o `None` si el cuerpo es un 422."""
    sides = _sides(match)
    wins = {side: 0 for side in sides}
    decided_at = None
    for number, scored in enumerate(body["round_scores"], start=1):
        if scored["red_points"] == scored["blue_points"]:
            return None
        wins[match["athlete_red_id"] if scored["red_points"] > scored["blue_points"] else match["athlete_blue_id"]] += 1
        if decided_at is None and max(wins.values()) >= ROUNDS_TO_WIN:
            decided_at = number
    winner_id = body.get("winner_id")
    if winner_id is not None and winner_id not in sides:
        return None
    if body.get("win_method", "points") == "points":
        if decided_at != len(body["round_scores"]) or decided_at is None:
            return None
        winner = max(wins, key=wins.get)
        return winner if winner_id in (None, winner) else None
    if winner_id is None or any(count >= ROUNDS_TO_WIN for side, count in wins.items() if side != winner_id):
        return None
    return winner_id


def expected_status_code(match: dict, next_match: dict | None, body: dict, now: datetime, window_minutes: int) -> int:
    if not is_correctable(match) or not within_window(match, now, window_minutes):
        return 409
    winner = expected_winner(match, body)
    if winner is None:
        return 422
    next_fought = next_match is not None and (bool(next_match["round_scores"]) or next_match["status"] != "pending")
    return 409 if winner != match["winner_id"] and next_fought else 200


def expected_result(match: dict, body: dict) -> dict:
    """Lo que queda en el combate tras una corrección aceptada."""
    winner = expected_winner(match, body)
    method = body.get("win_method", "points")
    loser = next(a for a in _sides(match) if a != winner)
    return {
        "status": "finished" if method == "points" or body["round_scores"] else "walkover",
        "winner_id": winner,
        "win_method": method,
        "forfeited_athlete_id": None if method == "points" else loser,
        "round_scores": [(n, r["red_points"], r["blue_points"]) for n, r in enumerate(body["round_scores"], start=1)],
    }


def snapshot(match: dict) -> dict:
    """El resultado de un combate como lo guarda la bitácora en `previous`."""
    return {
        "status": match["status"],
        "winner_id": match["winner_id"],
        "win_method": match["win_method"],
        "forfeited_athlete_id": match["forfeited_athlete_id"],
        "round_scores": [
            {"round_number": r["round_number"], "red_points": r["red_points"], "blue_points": r["blue_points"]}
            for r in match["round_scores"]
        ],
    }


def check_result(match: dict, expected: dict, previous_finished_at: str) -> None:
    got = {key: match[key] for key in ("status", "winner_id", "win_method", "forfeited_athlete_id")}
    got["round_scores"] = [(r["round_number"], r["red_points"], r["blue_points"]) for r in match["round_scores"]]
    assert got == expected, f"C1: el combate {match['id']} quedó {got}, debería ser {expected}"
    assert match["finished_at"] == previous_finished_at, f"C4: la corrección movió `finished_at` del combate {match['id']}"


def check_log(log: list[dict], before: list[dict], previous: dict | None, match_id: int) -> None:
    """C2: una corrección aceptada suma una fila con el valor de justo antes; una rechazada no suma nada."""
    stamps = [entry["corrected_at"] for entry in log]
    assert stamps == sorted(stamps), f"C3: la bitácora del combate {match_id} no viene de la más vieja a la más nueva"
    assert all(entry["corrected_by"] == "admin" for entry in log), f"C2: bitácora del combate {match_id} con otro usuario"
    if previous is None:
        assert log == before, f"C2: una corrección rechazada cambió la bitácora del combate {match_id}"
    else:
        assert len(log) == len(before) + 1 and log[:-1] == before, f"C2: la bitácora del combate {match_id} no sumó una sola fila"
        assert log[-1]["previous"] == previous, f"C2: `previous` de la bitácora no es el valor de antes: {log[-1]['previous']} != {previous}"
