import pytest

from tests.chaos.test_concurrent_requests import burst_mixed
from tests.conftest import database_is_sqlite
from tests.test_api_poomsae_scores import scene  # noqa: F401 (fixture)

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(database_is_sqlite(), reason="las carreras solo se ven con Postgres (DATABASE_URL)"),
]


def test_two_equal_scores_at_once_let_only_one_through(client, scene):  # noqa: F811
    url = "/api/v1/registrations/{}/poomsae-score"
    requests = [("PUT", url.format(scene[who]), {"json": {"score": 7.835}}) for who in ("a", "b", "c")]

    results = burst_mixed(client, requests)

    assert sorted(results) == [200, 422, 422]
    rows = client.get(f"/api/v1/categories/{scene['category']}/poomsae-ranking").json()
    assert [r["score"] for r in rows].count(7.835) == 1


def test_marking_absent_and_recording_the_score_at_once_never_leave_both(client, scene):  # noqa: F811
    for _ in range(5):
        for who in ("a", "b", "c"):
            client.delete(f"/api/v1/registrations/{scene[who]}/poomsae-absence")
            client.post(f"/api/v1/registrations/{scene[who]}/poomsae-score/corrections", json={"score": None})
        requests = []
        for number, who in enumerate(("a", "b", "c")):
            requests.append(("PUT", f"/api/v1/registrations/{scene[who]}/poomsae-absence", {"json": {"reason": "no_show"}}))
            requests.append(("PUT", f"/api/v1/registrations/{scene[who]}/poomsae-score", {"json": {"score": 7 + number}}))

        burst_mixed(client, requests)

        rows = client.get(f"/api/v1/categories/{scene['category']}/poomsae-ranking").json()
        assert not [r for r in rows if r["score"] is not None and r["absence"] is not None]
