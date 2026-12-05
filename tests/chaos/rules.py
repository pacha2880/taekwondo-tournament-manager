"""Las reglas del backlog, escritas aparte del código de `app` (ver `.claude/rules/tests-aleatorios.md`): con ellas se
decide qué resultado se espera. Si se importaran de `app`, un error de la regla se repetiría en la prueba y no se vería.
"""

from app.models import MatchStatus, WeighInStatus  # solo para nombrar los estados que lee de la base

GRADES = ["kup_10", "kup_9", "kup_8", "kup_7", "kup_6", "kup_5", "kup_4", "kup_3", "kup_2", "kup_1", "dan"]
MATCH_STATUSES_WITHOUT_PENDING = (MatchStatus.BYE, MatchStatus.FINISHED, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST)
DISQUALIFIED_WEIGH_IN = (WeighInStatus.DISQUALIFIED, WeighInStatus.NO_SHOW)


def next_power_of_two(n: int) -> int:
    size = 1
    while size < n:
        size *= 2
    return size


def grade_range(groups, index: int) -> tuple[str, str]:
    """Primer y último grado del grupo `index`: va desde su grado de inicio hasta el anterior al del grupo siguiente."""
    first = groups[index].from_grade.value
    last = GRADES[GRADES.index(groups[index + 1].from_grade.value) - 1] if index + 1 < len(groups) else GRADES[-1]
    return first, last


def weight_fits(weight_kg: float, category) -> bool:
    return (category.min_weight is None or weight_kg >= category.min_weight) and (
        category.max_weight is None or weight_kg <= category.max_weight
    )


def athlete_fits(athlete, category) -> bool:
    """Un atleta encaja en una categoría si coinciden el género, el peso, la edad (año del torneo menos año de
    nacimiento) y el grupo de grado."""
    age = category.tournament.date.year - athlete.birth_date.year
    if athlete.gender != category.gender or not weight_fits(athlete.weight_kg, category):
        return False
    if age < category.min_age or (category.max_age is not None and age > category.max_age):
        return False
    if category.grade_group is None:
        return True
    groups = category.tournament.grade_groups
    first, last = grade_range(groups, groups.index(category.grade_group))
    return GRADES.index(first) <= GRADES.index(athlete.grade.value) <= GRADES.index(last)
