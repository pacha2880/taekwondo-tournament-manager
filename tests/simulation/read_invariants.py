"""Invariantes de lectura de lo público del día del evento (hora estimada, `/live`, «Mis combates»).

Como el resto del oráculo, no importan `app`: son funciones puras sobre el JSON de la API. Los códigos van en el mensaje.
"""

from datetime import datetime, timedelta

PRIVATE_KEYS = {"ci", "birth_date", "weight_kg", "first_weight_kg", "second_weight_kg", "height_cm"}
NOT_PENDING = ("bye", "finished", "walkover", "no_contest")


def walk_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from walk_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk_keys(item)


def check_no_private_data(body, where: str) -> None:
    exposed = PRIVATE_KEYS & set(walk_keys(body))
    assert not exposed, f"R1: {where} muestra datos personales: {sorted(exposed)}"


def _parse(moment: str) -> datetime:
    return datetime.fromisoformat(moment.replace("Z", "+00:00"))


def check_queue_estimates(rows: list[dict], duration_minutes: int, where: str) -> None:
    """R2: la hora estimada no baja dentro de un área (cada combate no terminado empieza una duración después del
    anterior) y R3: un combate terminado no tiene hora estimada."""
    previous = None
    for row in rows:
        if row["status"] in NOT_PENDING:
            assert row["estimated_start_at"] is None, f"R3: {where}: el combate {row['id']} ({row['status']}) tiene hora estimada"
            continue
        if row["estimated_start_at"] is None:
            previous = None  # el torneo no tiene hora de inicio de los combates
            continue
        start = _parse(row["estimated_start_at"])
        if previous is not None:
            assert start == previous + timedelta(minutes=duration_minutes), (
                f"R2: {where}: el combate {row['id']} empieza a las {start}, tras uno que empezó a las {previous}"
            )
        previous = start
    positions = [row["queue_position"] for row in rows]
    assert positions == sorted(positions), f"R2: {where}: la cola no viene por número"


def check_my_matches(rows: list[dict], where: str, *, athlete_id: int | None = None, club_name: str | None = None) -> None:
    """R4: «Mis combates» nunca trae pases directos, repite un combate ni uno que no es del atleta o del club."""
    ids = [row["id"] for row in rows]
    assert len(ids) == len(set(ids)), f"R4: {where}: un combate repetido"
    for row in rows:
        assert row["status"] != "bye", f"R4: {where}: el pase directo {row['id']} aparece"
        if athlete_id is not None:
            assert athlete_id in (row["athlete_red_id"], row["athlete_blue_id"]), f"R4: {where}: el combate {row['id']} no es del atleta"
        if club_name is not None:
            assert club_name in (row["athlete_red_club_name"], row["athlete_blue_club_name"]), f"R4: {where}: el combate {row['id']} no es del club"


def check_live_board(board: dict, where: str) -> None:
    """R5: el combate en curso tiene rounds; la cola de `next_matches` solo tiene pendientes."""
    for area in board["areas"]:
        current = area["current_match"]
        if current is not None:
            assert current["status"] == "pending" and current["round_scores"], f"R5: {where}: el combate en curso no tiene rounds"
        for match in area["next_matches"]:
            assert match["status"] == "pending", f"R5: {where}: la cola de {area['name']} trae un combate {match['status']}"
