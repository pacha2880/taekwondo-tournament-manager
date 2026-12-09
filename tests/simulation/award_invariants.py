"""Invariantes de la premiación y el acta (0.12.0, códigos `A1`..`A6` del README), como funciones puras sobre el JSON de
la API. No importan `app`: los lugares se calculan de la llave y del podio que responde la API, con la fórmula del
backlog (2^(R-r)+1 a 2^(R-r+1))."""

from tests.simulation.invariants import DISQUALIFIED

AWARD_KEYS = {
    "registration_id",
    "athlete_id",
    "athlete_name",
    "club_name",
    "category_id",
    "category_name",
    "place_min",
    "place_max",
    "award_delivered",
    "award_delivered_at",
    "award_delivered_by",
}
PRIVATE_KEYS = {"ci", "birth_date", "weight_kg", "first_weight_kg", "second_weight_kg"}
LOST_STATUSES = ("finished", "walkover")


def all_keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in all_keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in all_keys(v)}
    return set()


def expected_places(bracket: dict | None, registrations: list[dict], podium: dict | None) -> dict[int, tuple[int, int] | None]:
    """{atleta: (lugar_min, lugar_max) o None} de una categoría. `podium` es su entrada de `GET /podiums` (None en
    Festival). Los lugares 1 a 3 son los del podio; el resto, de la ronda donde perdió."""
    medals = {}
    if podium:
        medals = {podium[kind]["id"]: place for place, kind in enumerate(("gold", "silver", "bronze"), start=1) if podium[kind]}
    rounds = bracket["size"].bit_length() - 1 if bracket else 0
    final_decided = bool(podium and podium["gold"])
    expected = {}
    for registration in registrations:
        athlete_id = registration["athlete"]["id"] if "athlete" in registration else registration["athlete_id"]
        place = None
        if podium is not None and registration["weigh_in_status"] not in DISQUALIFIED:
            if athlete_id in medals:
                place = (medals[athlete_id],) * 2
            elif bracket:
                lost = next(
                    (
                        m
                        for m in bracket["matches"]
                        if m["status"] in LOST_STATUSES
                        and athlete_id in (m["athlete_red_id"], m["athlete_blue_id"])
                        and m["winner_id"] not in (None, athlete_id)
                    ),
                    None,
                )
                if lost:
                    behind = rounds - lost["round_number"]
                    place = (4, 4) if behind == 1 and final_decided else (2**behind + 1, 2 ** (behind + 1))
        expected[athlete_id] = place
    return expected


def check_category_rows(rows: list[dict], expected: dict[int, tuple[int, int] | None], name: str) -> None:
    got = {r["athlete_id"]: (None if r["place_min"] is None else (r["place_min"], r["place_max"])) for r in rows}
    assert len(rows) == len(expected) and got == expected, f"A1/A2: lugares de {name} son {got}, deberían ser {expected}"


def check_rows_shape(rows: list[dict], category_order: list[int]) -> None:
    """A3: sin datos privados, categorías en orden y, dentro de cada una, por lugar (los sin lugar al final)."""
    assert all(r.keys() == AWARD_KEYS for r in rows), "A3: una fila de premiación no tiene exactamente los campos documentados"
    assert not PRIVATE_KEYS & all_keys(rows), "A3: la premiación muestra datos privados"
    position = [category_order.index(r["category_id"]) for r in rows]
    assert position == sorted(position), "A3: la premiación no viene por categoría"
    for category_id in set(position):
        mins = [r["place_min"] for r in rows if category_order.index(r["category_id"]) == category_id]
        assert mins == sorted(mins, key=lambda p: (p is None, p or 0)), f"A3: la categoría {category_id} no viene por lugar: {mins}"


def check_scoresheet(sheet: dict, bracket: dict | None, rows: list[dict], category: dict) -> None:
    """A5: el acta trae los combates de la llave por ronda y posición, y los lugares de la premiación; sin privados."""
    assert (sheet["category_id"], sheet["category_name"]) == (category["id"], category["name"]), "A5: el acta es de otra categoría"
    assert not PRIVATE_KEYS & all_keys(sheet), f"A5: el acta de {category['name']} muestra datos privados"
    expected_ids = sorted(((m["round_number"], m["slot"]), m["id"]) for m in bracket["matches"]) if bracket else []
    got_ids = [((m["round_number"], m["slot"]), m["id"]) for m in sheet["matches"]]
    assert got_ids == expected_ids, f"A5: los combates del acta de {category['name']} no son los de la llave"
    assert sheet["places"] == rows, f"A5: los lugares del acta de {category['name']} no son los de la premiación"
