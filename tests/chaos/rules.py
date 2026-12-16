from app.models import MatchStatus, WeighInStatus

GRADES = ["kup_10", "kup_9", "kup_8", "kup_7", "kup_6", "kup_5", "kup_4", "kup_3", "kup_2", "kup_1", "dan"]
MATCH_STATUSES_WITHOUT_PENDING = (MatchStatus.BYE, MatchStatus.FINISHED, MatchStatus.WALKOVER, MatchStatus.NO_CONTEST)
DISQUALIFIED_WEIGH_IN = (WeighInStatus.DISQUALIFIED, WeighInStatus.NO_SHOW)


def next_power_of_two(n: int) -> int:
    size = 1
    while size < n:
        size *= 2
    return size


def grade_range(groups, index: int) -> tuple[str, str]:
    first = groups[index].from_grade.value
    last = GRADES[GRADES.index(groups[index + 1].from_grade.value) - 1] if index + 1 < len(groups) else GRADES[-1]
    return first, last


def weight_fits(weight_kg: float, category) -> bool:
    return (category.min_weight is None or weight_kg >= category.min_weight) and (
        category.max_weight is None or weight_kg <= category.max_weight
    )


def athlete_fits(athlete, category) -> bool:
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
