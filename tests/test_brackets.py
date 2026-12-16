import random

import pytest

from app.services.brackets import (
    NotEnoughAthletes,
    Participant,
    draw_first_round_slots,
    next_power_of_two,
    seeding_order,
)


def test_next_power_of_two_and_seeding_order():
    expected = {1: 1, 2: 2, 3: 4, 4: 4, 5: 8, 7: 8, 8: 8, 9: 16}
    assert {n: next_power_of_two(n) for n in expected} == expected
    standard_seeding_of_a_bracket_of_8 = [1, 8, 4, 5, 2, 7, 3, 6]
    assert seeding_order(8) == standard_seeding_of_a_bracket_of_8
    for size in (1, 2, 4, 8, 16, 32):
        assert sorted(seeding_order(size)) == list(range(1, size + 1)), size


def _people(*clubs, disqualified_ids=()):
    return [Participant(i, club, i in disqualified_ids) for i, club in enumerate(clubs, start=1)]


def _matches(slots):
    return [(slots[i], slots[i + 1]) for i in range(0, len(slots), 2)]


def _same_club_fights(slots, participants):
    club = {p.athlete_id: p.club_id for p in participants}
    off = {p.athlete_id for p in participants if p.disqualified}
    return sum(
        1
        for a, b in _matches(slots)
        if a is not None and b is not None and not {a, b} & off and club[a] == club[b]
    )


def _draw(participants, seed=0):
    return draw_first_round_slots(participants, rng=random.Random(seed))


def test_draw_rejects_fewer_than_two_athletes():
    with pytest.raises(NotEnoughAthletes):
        _draw(_people("A"))


def test_draw_places_everyone_once_and_never_puts_two_byes_together():
    for n in range(2, 20):
        participants = _people(*[i % 3 for i in range(n)], disqualified_ids={1, 4})
        for seed in range(20):
            slots = _draw(participants, seed)
            assert len(slots) == next_power_of_two(n), (n, seed)
            assert sorted(s for s in slots if s is not None) == list(range(1, n + 1)), (n, seed)
            assert all(a is not None or b is not None for a, b in _matches(slots)), (n, seed)


def test_draw_is_the_same_with_the_same_seed_and_varies_with_others():
    participants = _people(*range(8))
    assert _draw(participants, 1) == _draw(participants, 1)
    assert len({tuple(_draw(participants, seed)) for seed in range(10)}) > 1


def test_draw_has_the_fewest_same_club_fights_possible():
    five_with_the_three_byes_to_the_big_club = ("A", "A", "A", "B", "C")
    six_with_two_byes_split_between_both_clubs = ("A", "A", "A", "B", "B", "B")
    cases = [
        (("A", "A", "B", "B"), 0),
        (("A", "A", "A", "B"), 1),
        (five_with_the_three_byes_to_the_big_club, 0),
        (six_with_two_byes_split_between_both_clubs, 0),
        (("A", "A", "A", "A", "B", "C"), 0),
        (("A", "A", "A", "A", "A", "B", "C", "D"), 1),
    ]
    for clubs, unavoidable in cases:
        participants = _people(*clubs)
        for seed in range(30):
            assert _same_club_fights(_draw(participants, seed), participants) == unavoidable, (clubs, seed)


def _byes(participants, seed):
    return [a or b for a, b in _matches(_draw(participants, seed)) if None in (a, b)]


def test_byes_go_to_enabled_athletes_and_to_a_disqualified_one_only_when_they_run_out():
    three_byes_three_enabled = _people("A", "B", "C", "D", "E", disqualified_ids={1, 2})
    three_byes_two_enabled = _people("A", "B", "C", "D", "E", disqualified_ids={1, 2, 3})
    for seed in range(20):
        assert sorted(_byes(three_byes_three_enabled, seed)) == [3, 4, 5]
        byes = _byes(three_byes_two_enabled, seed)
        assert {4, 5} < set(byes) and len(byes) == 3


def test_disqualified_athletes_face_enabled_ones_first_and_each_other_only_with_leftovers():
    two_dsq = _people("A", "B", "C", "D", "E", "F", disqualified_ids={1, 2})
    three_dsq = _people("A", "B", "C", "D", disqualified_ids={2, 3, 4})
    for seed in range(20):
        fights = [m for m in _matches(_draw(two_dsq, seed)) if None not in m]
        assert sorted(sum(1 for a in m if a in (1, 2)) for m in fights) == [1, 1]
        fights = [set(m) for m in _matches(_draw(three_dsq, seed))]
        assert any(f <= {2, 3, 4} and len(f) == 2 for f in fights)


def test_fights_against_a_disqualified_athlete_are_not_counted_as_clashes():
    one_bye_and_a_same_club_fight_against_the_disqualified = _people("A", "A", "A", disqualified_ids={3})
    for seed in range(20):
        draw = _draw(one_bye_and_a_same_club_fight_against_the_disqualified, seed)
        assert _same_club_fights(draw, one_bye_and_a_same_club_fight_against_the_disqualified) == 0


def test_same_club_pairing_varies_between_seeds_without_adding_clashes():
    participants = _people("A", "A", "B", "B", "C", "C", "D", "D")
    draws = {tuple(_matches(_draw(participants, seed))) for seed in range(30)}
    assert len(draws) > 10
    assert all(_same_club_fights(list(sum(d, ())), participants) == 0 for d in draws)
    a_rivals = {frozenset(m) for d in draws for m in d if 1 in m}
    assert len({club for rival in a_rivals for club in rival if rival and club > 2}) > 2
