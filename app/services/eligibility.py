import datetime
from typing import Protocol

from fastapi import HTTPException

from app.models import Athlete, Category, Gender, Grade
from app.services.category_structure import GRADES, grade_range


def weight_mismatch(weight_kg: float, category: Category) -> str | None:
    if category.min_weight is not None and weight_kg < category.min_weight:
        return "El peso del atleta es menor al mínimo de la categoría"
    if category.max_weight is not None and weight_kg > category.max_weight:
        return "El peso del atleta es mayor al máximo de la categoría"
    return None


class AthleteOrProposedValues(Protocol):
    gender: Gender
    weight_kg: float
    grade: Grade
    birth_date: datetime.date


def category_mismatch(athlete: AthleteOrProposedValues, category: Category) -> str | None:
    if athlete.gender != category.gender:
        return "El género del atleta no coincide con el de la categoría"
    mismatch = weight_mismatch(athlete.weight_kg, category)
    if mismatch:
        return mismatch

    age_by_birth_year = category.tournament.date.year - athlete.birth_date.year
    if age_by_birth_year < category.min_age or (category.max_age is not None and age_by_birth_year > category.max_age):
        ages = f"{category.min_age} a {category.max_age} años" if category.max_age is not None else f"{category.min_age} años o más"
        return f"La edad del atleta ({age_by_birth_year}) no corresponde a la categoría ({category.age_label}: {ages})"

    if category.grade_group is not None:
        groups = category.tournament.grade_groups
        first, last = grade_range(groups, groups.index(category.grade_group))
        if not GRADES.index(first) <= GRADES.index(athlete.grade) <= GRADES.index(last):
            return f"El grado del atleta no corresponde al grupo «{category.grade_group.name}» de la categoría"
    return None


def require_fit(athlete: Athlete, category: Category) -> None:
    mismatch = category_mismatch(athlete, category)
    if mismatch:
        raise HTTPException(422, mismatch)
