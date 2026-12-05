"""Caso 11 de «Mover y reordenar» (0.11.0): dos reordenamientos del mismo área a la vez. Solo contra Postgres."""

import pytest

from tests.chaos.test_concurrent_requests import assert_no_crash, burst_mixed
from tests.conftest import database_is_sqlite
from tests.queue_scene import areas_of, enroll_field, queue_of

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(database_is_sqlite(), reason="las carreras solo se ven con Postgres (DATABASE_URL)"),
]


def test_caso_11_dos_reordenamientos_a_la_vez_dejan_una_cola_de_uno_de_los_dos(
    client, tournament, find_category, set_tournament_status
):
    a1, _ = areas_of(client, tournament["id"])
    categories = enroll_field(client, find_category, tournament["id"], {"A": 5})
    client.put(
        f"/api/v1/tournaments/{tournament['id']}/category-areas",
        json={"area_id": a1["id"], "category_ids": [categories["A"]["id"]]},
    )
    set_tournament_status(client, tournament["id"], "in_progress")
    ids = [m["id"] for m in queue_of(client, a1["id"])]
    forward, backward = ids, list(reversed(ids))
    url = f"/api/v1/areas/{a1['id']}/queue"

    results = burst_mixed(
        client, [("PUT", url, {"json": {"match_ids": forward}}), ("PUT", url, {"json": {"match_ids": backward}})]
    )

    assert_no_crash(results)
    assert results == [200, 200]
    assert [m["id"] for m in queue_of(client, a1["id"])] in (forward, backward)
