import pytest

from app.models import Athlete, Category, Registration, Tournament, WeighInStatus
from tests.test_api_poomsae_scores import correct, enroll, make_poomsae_category, put


@pytest.fixture()
def tournament_id(category):
    return category["tournament_id"]


@pytest.fixture()
def build(client, club, category, db_session, set_tournament_status):
    set_tournament_status(client, category["tournament_id"], "in_progress")

    def _build(names, scores=(), minimums=(None, None, None)):
        poomsae = make_poomsae_category(db_session, db_session.get(Category, category["id"]))
        group = poomsae.grade_group
        group.poomsae_min_gold, group.poomsae_min_silver, group.poomsae_min_bronze = minimums
        registrations = enroll(db_session, club, poomsae, names)
        for registration_id, score in zip(registrations, scores):
            if score is not None:
                assert put(client, registration_id, score).status_code == 200
        athletes = [db_session.get(Registration, r).athlete_id for r in registrations]
        return poomsae.id, registrations, athletes

    return _build


@pytest.fixture()
def podium(client, tournament_id):
    def _podium(category_id):
        podiums = client.get(f"/api/v1/tournaments/{tournament_id}/podiums").json()
        found = next(p for p in podiums if p["category_id"] == category_id)
        assert found["without_fight"] is False
        return [found[medal] and found[medal]["id"] for medal in ("gold", "silver", "bronze")]

    return _podium


@pytest.fixture()
def awards(client, tournament_id):
    def _awards(category_id):
        rows = client.get(f"/api/v1/tournaments/{tournament_id}/awards").json()
        return [r for r in rows if r["category_id"] == category_id]

    return _awards


@pytest.fixture()
def club_ranking(client, tournament_id):
    return lambda: client.get(f"/api/v1/tournaments/{tournament_id}/ranking").json()


def test_medallas_con_tres_o_mas_con_puntaje_hay_oro_plata_y_un_solo_bronce(build, podium):
    category_id, _, athletes = build(["Ana", "Beto", "Carla", "Diego"], [7.5, 9.0, 8.0, 6.0])

    assert podium(category_id) == [athletes[1], athletes[2], athletes[0]]


def test_medallas_con_dos_con_puntaje_hay_oro_y_plata_sin_bronce(build, podium):
    category_id, _, athletes = build(["Ana", "Beto"], [7.5, 9.0])

    assert podium(category_id) == [athletes[1], athletes[0], None]


@pytest.mark.parametrize(
    "minimums, score, expected",
    [
        ((7.5, 7.0, 6.5), 7.5, 0),
        ((7.5, 7.0, 6.5), 8.2, 0),
        ((7.5, 7.0, 6.5), 7.4999, 1),
        ((7.5, 7.0, 6.5), 7.0, 1),
        ((7.5, 7.0, 6.5), 6.9999, 2),
        ((7.5, 7.0, 6.5), 6.5, 2),
        ((7.5, 7.0, 6.5), 6.4999, None),
        ((None, None, None), 0, 0),
        ((None, 7.0, 6.5), 3.0, 0),
        ((7.5, None, 6.5), 7.0, 1),
        ((7.5, 7.0, None), 1.0, 2),
    ],
)
def test_medallas_el_unico_inscrito_lleva_la_medalla_que_su_puntaje_alcanza(build, podium, minimums, score, expected):
    category_id, _, [athlete] = build(["Ana"], [score], minimums)

    medals = [None, None, None]
    if expected is not None:
        medals[expected] = athlete
    assert podium(category_id) == medals


def test_medallas_el_unico_inscrito_sin_puntaje_no_lleva_medalla(build, podium):
    category_id, _, _ = build(["Ana"], [], (7.5, 7.0, 6.5))

    assert podium(category_id) == [None, None, None]


def test_medallas_con_dos_inscritos_y_uno_con_puntaje_es_oro_por_orden_sin_minimo(build, podium):
    category_id, _, athletes = build(["Ana", "Beto"], [1.0], (9.0, 8.0, 7.0))

    assert podium(category_id) == [athletes[0], None, None]


def test_medallas_los_podios_incluyen_las_de_poomsae_en_el_orden_de_las_categorias(client, build, tournament_id):
    category_id, _, _ = build(["Ana"], [8.0])

    listed = [p["category_id"] for p in client.get(f"/api/v1/tournaments/{tournament_id}/podiums").json()]
    categories = client.get("/api/v1/categories", params={"tournament_id": tournament_id}).json()

    assert listed == [c["id"] for c in categories if not c["is_festival"]]
    assert category_id in listed
    assert {p["without_fight"] for p in client.get(f"/api/v1/tournaments/{tournament_id}/podiums").json() if p["category_id"] in {c["id"] for c in categories if c["discipline"] == "poomsae"}} == {False}


def test_medallas_los_candidatos_de_exhibicion_nunca_son_de_poomsae(client, build, tournament_id):
    build(["Ana"], [8.0])

    assert client.get(f"/api/v1/tournaments/{tournament_id}/exhibition-candidates").json() == []


def test_ranking_las_medallas_de_poomsae_suman_los_puntos_del_torneo(client, build, club, db_session, tournament_id, club_ranking):
    tournament = db_session.get(Tournament, tournament_id)
    tournament.points_gold, tournament.points_silver, tournament.points_bronze = 11, 5, 2
    db_session.commit()
    build(["Ana", "Beto", "Carla", "Diego"], [9.0, 8.0, 7.0, 6.0])

    [row] = club_ranking()
    assert (row["club_id"], row["gold"], row["silver"], row["bronze"], row["without_fight"], row["points"]) == (club["id"], 1, 1, 1, 0, 18)


def test_ranking_el_unico_inscrito_con_oro_por_el_minimo_suma_oro_y_no_sin_pelea(build, club_ranking):
    build(["Ana"], [8.0], (7.5, 7.0, 6.5))

    [row] = club_ranking()
    assert (row["gold"], row["without_fight"], row["points"]) == (1, 0, 7)


def test_ranking_el_unico_inscrito_sin_medalla_no_suma(build, club_ranking):
    build(["Ana"], [5.0], (7.5, 7.0, 6.5))

    assert club_ranking() == []


def test_ranking_un_atleta_con_medalla_en_combate_y_en_poomsae_suma_las_dos(build, category, db_session, club_ranking):
    _, _, [athlete_id] = build(["Ana"], [8.0])
    db_session.add(Registration(athlete_id=athlete_id, club_id=db_session.get(Athlete, athlete_id).club_id, category_id=category["id"], weigh_in_status=WeighInStatus.CLEARED))
    db_session.commit()

    [row] = club_ranking()
    assert (row["gold"], row["without_fight"], row["points"]) == (1, 1, 8)


def test_premiacion_hay_una_fila_por_competidor_de_poomsae_ordenadas_por_categoria(client, build, tournament_id):
    first, _, _ = build(["Ana", "Beto"], [8.0, 7.0])
    second, _, _ = build(["Carla"], [8.0])

    rows = client.get(f"/api/v1/tournaments/{tournament_id}/awards").json()
    poomsae_ids = [r["category_id"] for r in rows if r["category_id"] in (first, second)]

    assert poomsae_ids == [first, first, second]


def test_premiacion_el_lugar_es_el_de_la_clasificacion_y_del_1_al_3_coincide_con_el_podio(build, podium, awards):
    category_id, registrations, athletes = build(["Ana", "Beto", "Carla", "Diego", "Eva"], [6.0, 9.0, 7.0, 8.0, 5.0])

    rows = awards(category_id)

    assert [(r["registration_id"], r["place_min"], r["place_max"]) for r in rows] == [
        (registrations[1], 1, 1),
        (registrations[3], 2, 2),
        (registrations[2], 3, 3),
        (registrations[0], 4, 4),
        (registrations[4], 5, 5),
    ]
    assert podium(category_id) == [athletes[1], athletes[3], athletes[2]]


def test_premiacion_sin_puntaje_no_tiene_lugar_y_no_se_puede_marcar_la_entrega(client, build, awards):
    category_id, registrations, _ = build(["Ana", "Beto"], [8.0])

    unscored = next(r for r in awards(category_id) if r["registration_id"] == registrations[1])

    assert (unscored["place_min"], unscored["place_max"]) == (None, None)
    assert client.put(f"/api/v1/registrations/{registrations[1]}/award").status_code == 409


@pytest.mark.parametrize(
    ("minimums", "score", "place"),
    [((8.0, 7.0, 6.0), 6.0, 3), ((8.0, 7.0, 6.0), 5.99, None), ((None, None, None), 1.0, 1)],
    ids=["justo-el-minimo-de-bronce", "0,01-menos", "sin-minimos"],
)
def test_premiacion_el_unico_inscrito_tiene_lugar_solo_si_lleva_medalla(build, awards, minimums, score, place):
    category_id, _, _ = build(["Ana"], [score], minimums)

    [row] = awards(category_id)

    assert (row["place_min"], row["place_max"]) == (place, place)


def test_premiacion_al_unico_inscrito_sin_medalla_no_se_le_entrega(client, build, awards):
    category_id, [registration], _ = build(["Ana"], [5.99], (8.0, 7.0, 6.0))

    marked = client.put(f"/api/v1/registrations/{registration}/award")

    assert (marked.status_code, marked.json()["detail"]) == (409, "No llegó al puntaje mínimo: no tiene lugar")
    assert awards(category_id)[0]["award_delivered"] is False


def test_premiacion_lo_ya_entregado_al_unico_inscrito_sin_medalla_no_cambia_y_se_puede_desmarcar(client, build):
    _, [registration], _ = build(["Ana"], [6.0], (8.0, 7.0, 6.0))
    url = f"/api/v1/registrations/{registration}/award"
    delivered = client.put(url).json()
    assert correct(client, registration, 5.99).status_code == 200

    repeated = client.put(url)
    unmarked = client.delete(url)

    assert repeated.status_code == 200
    assert repeated.json() == {**delivered, "place_min": None, "place_max": None}
    assert unmarked.status_code == 200
    assert (unmarked.json()["place_min"], unmarked.json()["award_delivered"]) == (None, False)


def test_premiacion_con_dos_inscritos_el_lugar_no_mira_los_minimos(client, build, awards):
    category_id, registrations, _ = build(["Ana", "Beto"], [1.0, 2.0], (8.0, 7.0, 6.0))

    assert [(r["registration_id"], r["place_min"]) for r in awards(category_id)] == [(registrations[1], 1), (registrations[0], 2)]


def test_premiacion_el_unico_inscrito_con_plata_por_el_minimo_tiene_el_lugar_de_su_medalla(build, awards):
    category_id, _, _ = build(["Ana"], [7.2], (7.5, 7.0, 6.5))

    [row] = awards(category_id)

    assert (row["place_min"], row["place_max"]) == (2, 2)


def test_premiacion_marcar_y_desmarcar_la_entrega_es_como_en_combate(client, build):
    _, registrations, _ = build(["Ana", "Beto"], [8.0, 7.0])

    marked = client.put(f"/api/v1/registrations/{registrations[0]}/award").json()
    unmarked = client.delete(f"/api/v1/registrations/{registrations[0]}/award").json()

    assert marked["award_delivered"] is True and marked["award_delivered_by"] == "admin"
    assert unmarked["award_delivered"] is False and unmarked["award_delivered_at"] is None


def test_premiacion_el_acta_de_una_categoria_de_poomsae_da_422(client, build):
    category_id, _, _ = build(["Ana"], [8.0])

    resp = client.get(f"/api/v1/categories/{category_id}/scoresheet")

    assert resp.status_code == 422
    assert "combates" in resp.json()["detail"]


def test_los_puntajes_cargados_despues_recalculan_medallas_y_lugares_al_leer(client, build, podium, awards):
    category_id, registrations, athletes = build(["Ana", "Beto"], [8.0])

    assert podium(category_id) == [athletes[0], None, None]
    assert put(client, registrations[1], 9.0).status_code == 200
    assert podium(category_id) == [athletes[1], athletes[0], None]
    assert [r["registration_id"] for r in awards(category_id)] == [registrations[1], registrations[0]]
