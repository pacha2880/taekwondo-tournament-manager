"""Invariantes del torneo, como funciones puras sobre el JSON que devuelve la API.

No importan nada de `app`: son un oráculo independiente, así que una regla rota en el código no se «confirma» a sí
misma. Cada `check_*` lanza `AssertionError` con el porqué; `expected_*` calcula lo que la API debería responder.
"""

from collections import Counter

DISQUALIFIED = ("disqualified", "no_show")
UNDECIDED = ("pending", "failed_first", "second_allowed")
FINAL_STATUSES = ("bye", "finished", "walkover", "no_contest")
NOT_FOUGHT = ("bye", "walkover", "no_contest")
ROUNDS_TO_WIN = 2
GRADES = ["kup_10", "kup_9", "kup_8", "kup_7", "kup_6", "kup_5", "kup_4", "kup_3", "kup_2", "kup_1", "dan"]


# --- Categorías ---------------------------------------------------------------------------------------------------


def expected_category(athlete: dict, structure: dict, categories: list[dict], tournament_year: int) -> dict:
    """La única categoría del torneo en la que encaja el atleta, calculada desde la estructura (`GET
    /category-structure`) y no desde las reglas de inscripción."""
    age = tournament_year - int(athlete["birth_date"][:4])
    division = next(
        d for d in structure["age_divisions"] if d["from_age"] <= age and (d["to_age"] is None or age <= d["to_age"])
    )
    grade = GRADES.index(athlete["grade"])
    group = None
    if division["has_weight_divisions"]:
        group = next(
            g for g in structure["grade_groups"] if GRADES.index(g["from_grade"]) <= grade <= GRADES.index(g["to_grade"])
        )
    limits = division["weight_limits"][athlete["gender"]]
    position = sum(1 for limit in limits if athlete["weight_kg"] > limit)
    min_weight = round(limits[position - 1] + 0.1, 1) if division["has_weight_divisions"] and position > 0 else None
    max_weight = limits[position] if position < len(limits) else None
    matches = [
        c
        for c in categories
        if c["discipline"] == "sparring"
        and c["gender"] == athlete["gender"]
        and c["min_age"] == division["from_age"]
        and c["max_age"] == division["to_age"]
        and c["grade_group_id"] == (group["id"] if group else None)
        and c["min_weight"] == min_weight
        and c["max_weight"] == max_weight
    ]
    assert len(matches) == 1, f"I1: {len(matches)} categorías para {athlete['name']} (edad {age}, {athlete['grade']}, {athlete['weight_kg']} kg)"
    return matches[0]


def fits_weight(weight_kg: float, category: dict) -> bool:
    return (category["min_weight"] is None or weight_kg >= category["min_weight"]) and (
        category["max_weight"] is None or weight_kg <= category["max_weight"]
    )


# --- Estructura de la llave ---------------------------------------------------------------------------------------


def _by_position(bracket: dict) -> dict[tuple[int, int], dict]:
    return {(m["round_number"], m["slot"]): m for m in bracket["matches"]}


def _sides(match: dict) -> list[int]:
    return [a for a in (match["athlete_red_id"], match["athlete_blue_id"]) if a is not None]


def check_bracket_structure(bracket: dict, registrations: list[dict]) -> None:
    """B2–B6 recién sorteada. `registrations` son las de la categoría, con `weigh_in_status` ya cerrado."""
    athletes = {r["athlete"]["id"]: r for r in registrations}
    disqualified = {a for a, r in athletes.items() if r["weigh_in_status"] in DISQUALIFIED}
    n, size = len(athletes), bracket["size"]
    assert size >= n > size // 2, f"B2: llave de {size} para {n} inscritos"
    matches = _by_position(bracket)
    assert len(matches) == len(bracket["matches"]) == size - 1, f"B2: {len(bracket['matches'])} combates en llave de {size}"
    rounds = size.bit_length() - 1
    for r in range(1, rounds + 1):
        for s in range(size >> r):
            assert (r, s) in matches, f"B2: falta el combate ronda {r} slot {s}"
    ids = {m["id"]: position for position, m in matches.items()}
    for (r, s), match in matches.items():
        expected_next = None if r == rounds else matches[(r + 1, s // 2)]["id"]
        assert match["next_match_id"] == expected_next, f"B3: ronda {r} slot {s} avanza a {ids.get(match['next_match_id'])}"

    first_round = [matches[(1, s)] for s in range(size // 2)]
    seen = [a for m in first_round for a in _sides(m)]
    assert sorted(seen) == sorted(athletes), "B4: la primera ronda no tiene a cada inscrito exactamente una vez"
    byes = [m for m in first_round if len(_sides(m)) == 1]
    assert all(_sides(m) for m in first_round), "B4: combate de primera ronda con dos lados vacíos"
    assert len(byes) == size - n, f"B4: {len(byes)} lugares vacíos, deberían ser {size - n}"

    # B5: reglas del sorteo.
    enabled_count = n - len(disqualified)
    byes_to_disqualified = sum(1 for m in byes if _sides(m)[0] in disqualified)
    assert byes_to_disqualified == max(0, len(byes) - enabled_count), "B5: un descalificado tiene pase directo habiendo habilitados sin él"
    pairs = [m for m in first_round if len(_sides(m)) == 2]
    left_enabled = sum(1 for m in pairs for a in _sides(m) if a not in disqualified)
    left_disqualified = sum(1 for m in pairs for a in _sides(m) if a in disqualified)
    both_disqualified = sum(1 for m in pairs if all(a in disqualified for a in _sides(m)))
    assert both_disqualified == max(0, left_disqualified - left_enabled) // 2, "B5: dos descalificados se cruzan habiendo habilitados libres"
    enabled_pairs = [m for m in pairs if not any(a in disqualified for a in _sides(m))]
    pool = Counter(athletes[a]["athlete"]["club_id"] for m in enabled_pairs for a in _sides(m))
    clashes = sum(1 for m in enabled_pairs if len({athletes[a]["athlete"]["club_id"] for a in _sides(m)}) == 1)
    if pool:
        unavoidable = max(0, max(pool.values()) - sum(pool.values()) // 2)
        assert clashes == unavoidable, f"B5: {clashes} cruces del mismo club, el mínimo es {unavoidable}"

    # B6: estado inicial de la primera ronda.
    for m in first_round:
        fighters = [a for a in _sides(m) if a not in disqualified]
        if len(_sides(m)) == 1 and fighters:
            expected = "bye"
        elif len(fighters) == 1:
            expected = "walkover"
        elif not fighters:
            expected = "no_contest"
        else:
            expected = "pending"
        assert m["status"] == expected, f"B6: combate {m['id']} está {m['status']}, debería estar {expected}"


# --- Avance -------------------------------------------------------------------------------------------------------


def _fought_loser(match: dict) -> int | None:
    if match["status"] != "finished":
        return None
    return next(a for a in _sides(match) if a != match["winner_id"])


def check_bracket_progress(bracket: dict, disqualified: set[int]) -> None:
    """P1–P7 en cualquier momento del torneo."""
    matches = _by_position(bracket)
    rounds = bracket["size"].bit_length() - 1
    for (r, s), m in matches.items():
        sides = _sides(m)
        where = f"combate {m['id']} (ronda {r}, slot {s}, {m['status']})"
        # P1
        if m["status"] in ("bye", "walkover", "finished"):
            assert m["winner_id"] in sides, f"P1: {where} tiene ganador {m['winner_id']}, que no es uno de sus lados"
            assert m["winner_id"] not in disqualified, f"P1/P4: {where} lo gana un descalificado"
        else:
            assert m["winner_id"] is None, f"P1: {where} tiene ganador sin estar resuelto"
        assert len(set(sides)) == len(sides), f"P7: {where} enfrenta a un atleta consigo mismo"
        # P3
        scores = m["round_scores"]
        assert [rs["round_number"] for rs in scores] == list(range(1, len(scores) + 1)), f"P3: {where} tiene rounds salteados"
        wins = Counter()
        for rs in scores:
            assert rs["red_points"] != rs["blue_points"], f"P3: {where} tiene un round empatado"
            expected = m["athlete_red_id"] if rs["red_points"] > rs["blue_points"] else m["athlete_blue_id"]
            assert rs["round_winner_id"] == expected, f"P3: {where} round {rs['round_number']} con ganador equivocado"
            wins[rs["round_winner_id"]] += 1
        if m["status"] == "finished" and m["forfeited_athlete_id"] is None:
            loser = _fought_loser(m)
            assert wins[m["winner_id"]] == ROUNDS_TO_WIN > wins[loser], f"P3: {where} terminado con rounds {dict(wins)}"
            assert scores[-1]["round_winner_id"] == m["winner_id"], f"P3: {where} el último round no es del ganador"
        elif m["status"] == "finished":  # abandono o descalificación en medio del combate, o corregido: los rounds quedan
            assert scores, f"P3: {where} terminado por abandono sin rounds (sería un walkover)"
            assert all(w < ROUNDS_TO_WIN for side, w in wins.items() if side != m["winner_id"]), f"P3: {where} lo pierde por abandono quien ya había ganado {dict(wins)}"
        else:
            assert all(w < ROUNDS_TO_WIN for w in wins.values()), f"P3: {where} sin terminar con {dict(wins)}"
        # P5
        if m["status"] in NOT_FOUGHT:
            assert not scores, f"P5: {where} no se pelea y tiene rounds"
        if m["forfeited_athlete_id"] is not None:
            assert m["status"] in ("walkover", "finished") and m["forfeited_athlete_id"] in sides, f"P5: {where} con retiro inconsistente"
            assert (m["status"] == "finished") == bool(scores), f"P5: {where} con retiro: `finished` si y solo si tiene rounds"
            assert m["winner_id"] != m["forfeited_athlete_id"], f"P5: {where} lo gana quien se retiró"
        # P4
        if r > 1:
            assert not (set(sides) & disqualified), f"P4: {where} tiene un descalificado después de la primera ronda"
            # P2: cada lado es el ganador de su combate de origen.
            for side, origin_slot in (("athlete_red_id", 2 * s), ("athlete_blue_id", 2 * s + 1)):
                origin = matches[(r - 1, origin_slot)]
                assert m[side] == origin["winner_id"], f"P2: {where} {side}={m[side]}, su origen {origin['id']} dio {origin['winner_id']}"
            # P6: cascada completa.
            origins = [matches[(r - 1, 2 * s)], matches[(r - 1, 2 * s + 1)]]
            if m["status"] == "pending" and all(o["status"] in FINAL_STATUSES for o in origins):
                assert all(o["winner_id"] for o in origins), f"P6: {where} sigue pendiente con un origen sin ganador"
    # P7: nadie pierde dos veces ni aparece dos veces en una ronda.
    for r in range(1, rounds + 1):
        in_round = [a for (rr, _), m in matches.items() if rr == r for a in _sides(m)]
        assert len(in_round) == len(set(in_round)), f"P7: un atleta aparece dos veces en la ronda {r}"


def check_win_methods(bracket: dict) -> None:
    """K1: `win_method` es `points` si terminó por los rounds, `withdrawal` o `disqualification` si hubo retiro
    (`forfeited_athlete_id`), y nulo en lo demás (pase directo, `walkover` automático, `no_contest`, sin terminar)."""
    for m in bracket["matches"]:
        where = f"combate {m['id']} ({m['status']})"
        if m["forfeited_athlete_id"] is not None:
            assert m["win_method"] in ("withdrawal", "disqualification"), f"K1: {where} con retiro y `win_method` {m['win_method']}"
        elif m["status"] == "finished":
            assert m["win_method"] == "points", f"K1: {where} terminado por puntos y `win_method` {m['win_method']}"
        else:
            assert m["win_method"] is None, f"K1: {where} con `win_method` {m['win_method']}"


def is_undoable_forfeit(match: dict, following: dict | None) -> bool:
    """K4: se deshace un retiro si el combate tiene `forfeited_athlete_id`, ningún lado ganó ya por puntos los rounds
    cargados y el combate siguiente sigue `pending` y sin rounds."""
    wins = Counter(r["round_winner_id"] for r in match["round_scores"])
    if match["forfeited_athlete_id"] is None or any(count >= ROUNDS_TO_WIN for count in wins.values()):
        return False
    return following is None or (following["status"] == "pending" and not following["round_scores"])


def is_finished(bracket: dict) -> bool:
    return all(m["status"] in FINAL_STATUSES for m in bracket["matches"])


def ready_matches(bracket: dict) -> list[dict]:
    return [m for m in bracket["matches"] if m["status"] == "pending" and len(_sides(m)) == 2]


# --- Podio y ranking ----------------------------------------------------------------------------------------------


def expected_medals(bracket: dict | None, registrations: list[dict]) -> tuple[tuple, bool]:
    """(oro, plata, bronce) y `without_fight`, según las reglas de Podios de `docs/API.md`."""
    if bracket is None:
        cleared = [r for r in registrations if r["weigh_in_status"] not in DISQUALIFIED]
        if len(registrations) == 1 and cleared:
            return (cleared[0]["athlete"]["id"], None, None), True
        return (None, None, None), False

    matches = _by_position(bracket)
    rounds = bracket["size"].bit_length() - 1
    final = matches[(rounds, 0)]
    if final["status"] not in ("finished", "walkover"):
        return (None, None, None), False
    gold = final["winner_id"]
    silver = _fought_loser(final) or final["forfeited_athlete_id"]
    bronze = None
    if rounds >= 2:
        semis = [matches[(rounds - 1, 0)], matches[(rounds - 1, 1)]]
        own = next(m for m in semis if m["winner_id"] == gold)
        other = next(m for m in semis if m is not own)
        if silver is None:
            silver = _fought_loser(own) or own["forfeited_athlete_id"]
        fought = [_fought_loser(own), _fought_loser(other)]
        bronze = next((a for a in fought if a is not None and a != silver), None)
        if bronze is None and not any(fought):
            bronze = next((f for f in (own["forfeited_athlete_id"], other["forfeited_athlete_id"]) if f and f != silver), None)
    real_rival = any(
        gold in _sides(m) and (m["status"] == "finished" or m["forfeited_athlete_id"] is not None) for m in bracket["matches"]
    )
    return (gold, silver, bronze), not real_rival


def check_medals(medals: tuple, disqualified: set[int]) -> None:
    """T2–T3: medallas distintas, sin descalificados, y sin plata ni bronce si no hay oro."""
    present = [a for a in medals if a is not None]
    assert len(present) == len(set(present)), f"T3: un atleta con dos medallas {medals}"
    assert not (set(present) & disqualified), f"T3: un descalificado con medalla {medals}"
    if medals[0] is None:
        assert medals == (None, None, None), f"T3: medallas sin campeón {medals}"


def expected_ranking(podiums: list[dict], festival_club_ids: list[int], categories_with_bracket: set[int], points: dict) -> dict:
    """Ranking por club_id (sin el orden), contando medallas del podio y niños de Festival."""
    tally: dict[int, Counter] = {}
    for podium in podiums:
        for kind in ("gold", "silver", "bronze"):
            athlete = podium[kind]
            if athlete is None:
                continue
            if kind == "gold" and podium["category_id"] not in categories_with_bracket:
                kind = "without_fight"
            tally.setdefault(athlete["club_id"], Counter())[kind] += 1
    for club_id in festival_club_ids:
        tally.setdefault(club_id, Counter())["festival"] += 1
    return {
        club_id: {
            "points": sum(count[kind] * points[kind] for kind in points),
            **{kind: count[kind] for kind in points},
        }
        for club_id, count in tally.items()
    }
