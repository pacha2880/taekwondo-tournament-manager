"""El oráculo de lecturas detecta lo que tiene que detectar (si no, un invariante que nunca falla no prueba nada)."""

import pytest

from tests.simulation import read_invariants as inv


def _row(id, position, status="pending", start=None, **extra):
    return {"id": id, "queue_position": position, "status": status, "estimated_start_at": start, **extra}


def test_a_queue_with_consecutive_estimates_passes():
    rows = [_row(1, 1, "finished"), _row(2, 2, start="2027-05-10T13:00:00Z"), _row(3, 3, start="2027-05-10T13:10:00Z")]

    inv.check_queue_estimates(rows, 10, "área")


@pytest.mark.parametrize(
    "rows",
    [
        [_row(1, 1, start="2027-05-10T13:10:00Z"), _row(2, 2, start="2027-05-10T13:00:00Z")],  # la hora baja
        [_row(1, 1, "finished", start="2027-05-10T13:00:00Z")],  # un terminado con hora
        [_row(2, 2, start="2027-05-10T13:00:00Z"), _row(1, 1, start="2027-05-10T13:10:00Z")],  # cola desordenada
    ],
)
def test_a_queue_that_breaks_the_estimates_fails(rows):
    with pytest.raises(AssertionError):
        inv.check_queue_estimates(rows, 10, "área")


def test_private_data_anywhere_in_the_body_fails():
    with pytest.raises(AssertionError, match="R1"):
        inv.check_no_private_data({"areas": [{"current_match": {"athlete": {"birth_date": "2010-01-01"}}}]}, "/live")


def test_my_matches_reject_byes_repeats_and_foreign_matches():
    mine = {"athlete_red_id": 7, "athlete_blue_id": 8, "athlete_red_club_name": "A", "athlete_blue_club_name": "B"}

    inv.check_my_matches([_row(1, 1, **mine)], "atleta", athlete_id=7, club_name="B")
    for rows, kwargs in (
        ([_row(1, 1, "bye", **mine)], {"athlete_id": 7}),
        ([_row(1, 1, **mine), _row(1, 2, **mine)], {"athlete_id": 7}),
        ([_row(1, 1, **mine)], {"athlete_id": 9}),
        ([_row(1, 1, **mine)], {"club_name": "C"}),
    ):
        with pytest.raises(AssertionError):
            inv.check_my_matches(rows, "atleta", **kwargs)
