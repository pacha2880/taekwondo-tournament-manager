import random
from dataclasses import dataclass, field
from datetime import date

from app.services.category_structure import COPA_DIAMANTE_AGE_DIVISIONS, COPA_DIAMANTE_GRADE_GROUPS, FESTIVAL_MAX_AGE

GRADES = ["kup_10", "kup_9", "kup_8", "kup_7", "kup_6", "kup_5", "kup_4", "kup_3", "kup_2", "kup_1", "dan"]
GENDERS = ["male", "female"]
TOURNAMENT_DATE = date(2026, 11, 15)
FESTIVAL_DIVISION = 0

WEIGH_IN_PLANS = {
    "cleared": 80,
    "fail_then_clear": 4,
    "fail_then_disqualify": 4,
    "fail_disqualified": 4,
    "fail_undecided": 2,
    "second_undecided": 2,
    "no_show": 4,
}
CELL_SIZES = [(1, 20), (2, 20), (3, 15), (4, 10), (5, 8), (6, 5), (7, 4), (8, 5), (9, 3), (12, 3), (16, 4), (17, 2), (24, 1)]


@dataclass(frozen=True)
class Cell:
    group: int | None
    division: int
    gender: str
    weight_position: int | None


@dataclass
class AthleteSpec:
    name: str
    ci: str | None
    birth_date: date
    gender: str
    grade: str
    weight_kg: float
    club: int
    cell: Cell
    weigh_in_plan: str
    weigh_in_weights: list[float] = field(default_factory=list)


@dataclass
class Structure:
    grade_groups: list[tuple[str, str]]
    age_divisions: list[tuple[str, int, list[float], list[float]]]
    is_default: bool

    def limits(self, division: int, gender: str) -> list[float]:
        _, _, male, female = self.age_divisions[division]
        return male if gender == "male" else female

    def put_payload_without_festival(self, last_group_id_the_api_requires_kept: int) -> dict:
        groups = [{"name": name, "from_grade": grade} for name, grade in self.grade_groups]
        groups[-1]["id"] = last_group_id_the_api_requires_kept
        divisions = [
            {"name": name, "from_age": from_age, "weight_limits": {"male": male, "female": female}}
            for name, from_age, male, female in self.age_divisions[1:]
        ]
        return {"grade_groups": groups, "age_divisions": divisions}


@dataclass
class TournamentSpec:
    seed: int
    structure: Structure
    clubs: list[str]
    athletes: list[AthleteSpec]

    def summary(self) -> str:
        sizes: dict[Cell, int] = {}
        for athlete in self.athletes:
            sizes[athlete.cell] = sizes.get(athlete.cell, 0) + 1
        structure = "Copa Diamante" if self.structure.is_default else "estructura al azar"
        return (
            f"semilla {self.seed}: {structure}, {len(self.clubs)} clubes, {len(self.athletes)} atletas en "
            f"{len(sizes)} categorías {sorted(sizes.values(), reverse=True)}"
        )


def _weighted(rng: random.Random, options) -> object:
    values, weights = zip(*options)
    return rng.choices(values, weights=weights)[0]


def _random_limits(rng: random.Random) -> list[float]:
    limits = []
    limit = rng.uniform(20, 45)
    for _ in range(rng.choice([0, 1, 2, 3, 4, 6])):
        limits.append(round(limit, 1))
        limit += rng.choice([0.1, 0.5, 2, 4, 6, 10])
    return limits


def random_structure(rng: random.Random) -> Structure:
    cuts = sorted(rng.sample(range(1, len(GRADES)), rng.randint(0, 3)))
    grade_groups = [(f"Grupo {i + 1}", GRADES[start]) for i, start in enumerate([0, *cuts])]
    ages = sorted(rng.sample(range(FESTIVAL_MAX_AGE + 2, 41), rng.randint(0, 4)))
    divisions = [("Festival", 0, [], [])] + [
        (f"Edad {i + 1}", from_age, _random_limits(rng), _random_limits(rng))
        for i, from_age in enumerate([FESTIVAL_MAX_AGE + 1, *ages])
    ]
    return Structure(grade_groups, divisions, is_default=False)


def default_structure() -> Structure:
    divisions = [(name, from_age, male or [], female or []) for name, from_age, male, female in COPA_DIAMANTE_AGE_DIVISIONS]
    return Structure([(name, grade.value) for name, grade in COPA_DIAMANTE_GRADE_GROUPS], divisions, is_default=True)


def weight_bounds(limits: list[float], position: int) -> tuple[float | None, float | None]:
    lower = round(limits[position - 1] + 0.1, 1) if position > 0 else None
    upper = limits[position] if position < len(limits) else None
    return lower, upper


def _random_cell(rng: random.Random, structure: Structure) -> Cell:
    gender = rng.choice(GENDERS)
    if rng.random() < 0.12:
        return Cell(None, FESTIVAL_DIVISION, gender, None)
    division = rng.randrange(1, len(structure.age_divisions))
    group = rng.randrange(len(structure.grade_groups))
    return Cell(group, division, gender, rng.randrange(len(structure.limits(division, gender)) + 1))


def _weight_inside(rng: random.Random, lower: float | None, upper: float | None) -> float:
    edge = rng.random()
    if lower is not None and edge < 0.15:
        return lower
    if upper is not None and edge > 0.85:
        return upper
    low = lower if lower is not None else max((upper or 60) - 8, 1.0)
    high = upper if upper is not None else low + 30
    return round(rng.uniform(low, high), 1)


def _weight_outside(rng: random.Random, lower: float | None, upper: float | None) -> float | None:
    miss = rng.choice([0.1, round(rng.uniform(0.2, 4), 1)])
    if upper is not None and (lower is None or lower <= 1 or rng.random() < 0.7):
        return round(upper + miss, 1)
    if lower is not None and lower > 1:
        return round(max(lower - miss, 0.1), 1)
    return None


def _age_and_grade(rng: random.Random, structure: Structure, cell: Cell) -> tuple[int, str]:
    if cell.division == FESTIVAL_DIVISION:
        return rng.randint(4, FESTIVAL_MAX_AGE), rng.choice(GRADES[:4])
    divisions = structure.age_divisions
    from_age = divisions[cell.division][1]
    to_age = divisions[cell.division + 1][1] - 1 if cell.division + 1 < len(divisions) else from_age + 20
    groups = structure.grade_groups
    first = GRADES.index(groups[cell.group][1])
    last = GRADES.index(groups[cell.group + 1][1]) - 1 if cell.group + 1 < len(groups) else len(GRADES) - 1
    return rng.randint(from_age, to_age), GRADES[rng.randint(first, last)]


def _weigh_in(rng: random.Random, structure: Structure, cell: Cell) -> tuple[float, str, list[float]]:
    if cell.division == FESTIVAL_DIVISION:
        return round(rng.uniform(15, 40), 1), "festival", []
    lower, upper = weight_bounds(structure.limits(cell.division, cell.gender), cell.weight_position)
    plan = _weighted(rng, WEIGH_IN_PLANS.items())
    outside = _weight_outside(rng, lower, upper)
    division_without_limits_nobody_misses_weight = outside is None
    if division_without_limits_nobody_misses_weight and plan not in ("cleared", "no_show"):
        plan = "cleared"
    weights = {
        "cleared": lambda: [_weight_inside(rng, lower, upper)],
        "fail_then_clear": lambda: [outside, _weight_inside(rng, lower, upper)],
        "fail_then_disqualify": lambda: [outside, _weight_outside(rng, lower, upper)],
        "fail_disqualified": lambda: [outside],
        "fail_undecided": lambda: [outside],
        "second_undecided": lambda: [outside],
        "no_show": lambda: [],
    }[plan]()
    declared_weight = _weight_inside(rng, lower, upper)
    return declared_weight, plan, weights


def _athlete(rng: random.Random, structure: Structure, cell: Cell, index: int, club: int) -> AthleteSpec:
    age, grade = _age_and_grade(rng, structure, cell)
    declared_weight, plan, weights = _weigh_in(rng, structure, cell)
    birth_date = date(TOURNAMENT_DATE.year - age, rng.randint(1, 12), rng.randint(1, 28))
    with_ci = cell.division != FESTIVAL_DIVISION and rng.random() < 0.8
    return AthleteSpec(
        name=f"Atleta {index:03d}",
        ci=str(1_000_000 + index) if with_ci else None,
        birth_date=birth_date,
        gender=cell.gender,
        grade=grade,
        weight_kg=declared_weight,
        club=club,
        cell=cell,
        weigh_in_plan=plan,
        weigh_in_weights=weights,
    )


def generate_tournament(seed: int) -> TournamentSpec:
    rng = random.Random(seed)
    structure = random_structure(rng) if rng.random() < 1 / 3 else default_structure()
    clubs = [f"Club {i + 1}" for i in range(rng.randint(1, 6))]
    club_weights_sometimes_one_dominates_to_force_same_club_draws = [rng.choice([1, 1, 2, 6]) for _ in clubs]
    cells = {_random_cell(rng, structure): _weighted(rng, CELL_SIZES) for _ in range(rng.randint(2, 8))}
    athletes = []
    for cell, size in cells.items():
        for _ in range(size):
            club = rng.choices(
                range(len(clubs)), weights=club_weights_sometimes_one_dominates_to_force_same_club_draws
            )[0]
            athletes.append(_athlete(rng, structure, cell, len(athletes), club))
    return TournamentSpec(seed, structure, clubs, athletes)
