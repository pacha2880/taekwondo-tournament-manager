from pydantic import BaseModel, Field

from app.models import Discipline, Gender, Grade
from app.schemas.athletes import WeightKg
from app.schemas.base import Int4, Int4Id, OrmRead
from app.schemas.poomsae import PoomsaeScoreValue


class CategoryBase(BaseModel):
    tournament_id: Int4Id = Field(description="Id del torneo al que pertenece la categoría. El torneo debe existir.")
    discipline: Discipline = Field(
        default=Discipline.SPARRING,
        description="Modalidad: `sparring` (combate, el valor por defecto) o `poomsae` (formas).",
    )
    gender: Gender = Field(description="Género de la categoría. Solo se inscriben atletas del mismo género.")
    age_label: str = Field(max_length=60, description="Nombre del rango de edad.", examples=["Cadete"])
    min_age: Int4 = Field(description="Edad mínima, en años.", examples=[12])
    max_age: Int4 | None = Field(
        default=None, description="Edad máxima, en años. Si es nulo, no hay tope.", examples=[14]
    )
    weight_label: str = Field(max_length=60, description="Nombre de la división de peso.", examples=["48.1–55 kg"])
    min_weight: float | None = Field(
        default=None,
        description="Peso mínimo en kg, con un decimal como máximo. Si se define, no se inscriben atletas más livianos.",
    )
    max_weight: float | None = Field(
        default=None,
        description="Peso máximo en kg, con un decimal como máximo. Si se define, no se inscriben atletas más pesados.",
        examples=[45],
    )
    rounds_to_win: Int4 = Field(
        default=2,
        description="Rounds que hay que ganar para ganar un combate (2 equivale a un combate al mejor de 3).",
    )


class CategoryRead(CategoryBase, OrmRead):
    id: int = Field(description="Identificador de la categoría.")
    grade_group_id: int | None = Field(description="Id del grupo de grado de la categoría. Es nulo en Festival.")
    grade_group_name: str | None = Field(
        description="Nombre del grupo de grado (por ejemplo `Novatos`). Es nulo en Festival.",
        examples=["Novatos"],
    )
    name: str = Field(
        description="Nombre completo de la categoría, listo para mostrar: grupo de grado, edad, género y peso, "
        "separados por ` · `. Distingue categorías que solo difieren en el grupo de grado.",
        examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"],
    )
    has_bracket: bool = Field(
        description="Si la categoría ya tiene la llave generada. Mientras es `false`, lo que se muestra al público es "
        "la lista de inscritos (`GET /categories/{id}/registrants`)."
    )
    is_festival: bool = Field(
        description="Si es de Festival: no se pesa ni tiene llave, y lo que se muestra es la lista de inscritos "
        "(`GET /categories/{id}/registrants`)."
    )
    area_id: int | None = Field(
        default=None,
        description="Id del área donde pelea la categoría entera. Es nulo mientras el admin no la asigna; al iniciar el "
        "torneo, las que no tienen área reciben una.",
    )


class GradeGroupRead(BaseModel):
    id: int = Field(description="Identificador del grupo de grado. Se conserva al editar la estructura.")
    name: str = Field(description="Nombre del grupo.", examples=["Novatos"])
    from_grade: Grade = Field(description="Primer grado del grupo.")
    to_grade: Grade = Field(
        description="Último grado del grupo: el anterior al primero del grupo siguiente (el último grupo llega hasta "
        "`dan`)."
    )
    poomsae_min_gold: float | None = Field(
        description="Puntaje mínimo de poomsae para que el único inscrito de una categoría del grupo lleve oro. Nulo: "
        "sin mínimo."
    )
    poomsae_min_silver: float | None = Field(description="Igual que `poomsae_min_gold`, para la plata.")
    poomsae_min_bronze: float | None = Field(
        description="Igual que `poomsae_min_gold`, para el bronce. Por debajo, el único inscrito no lleva medalla."
    )


class WeightLimitsRead(BaseModel):
    male: list[float] = Field(
        description="Límites superiores de las divisiones de peso masculinas, en kg y de menor a mayor. Cada división "
        "va desde el límite anterior + 0,1 hasta el suyo, y la última es «más de» el último límite.",
        examples=[[48, 55, 63, 73]],
    )
    female: list[float] = Field(description="Igual que `male`, para las divisiones femeninas.", examples=[[44, 49, 55, 63]])


class AgeDivisionRead(BaseModel):
    id: int = Field(description="Identificador de la división de edad. Se conserva al editar la estructura.")
    name: str = Field(description="Nombre de la división.", examples=["Junior"])
    from_age: int = Field(
        description="Edad mínima. La edad se cuenta por año de nacimiento: año del torneo menos año de nacimiento.",
        examples=[15],
    )
    to_age: int | None = Field(
        description="Edad máxima: la anterior a la mínima de la división siguiente. Es nula en la última (sin tope).",
        examples=[17],
    )
    has_weight_divisions: bool = Field(
        description="Si se divide por peso. Si es `false` (por ejemplo Festival), hay una sola categoría por grupo y "
        "género, sin importar el peso."
    )
    weight_limits: WeightLimitsRead = Field(description="Divisiones de peso por género (vacías si no se divide por peso).")


class CategoryStructureRead(BaseModel):
    __doc__ = (
        "Estructura de categorías de un torneo: sus categorías son todas las combinaciones de grupo de grado, género,\n"
        "división de edad y división de peso."
    )

    grade_groups: list[GradeGroupRead] = Field(
        description="Grupos de grado, de menor a mayor. Entre todos cubren cada grado exactamente una vez."
    )
    age_divisions: list[AgeDivisionRead] = Field(
        description="Divisiones de edad, de menor a mayor. Entre todas cubren cada edad exactamente una vez."
    )


class GradeGroupInput(BaseModel):
    id: int | None = Field(
        default=None,
        description="Id de un grupo que ya existe, para conservarlo (y sus categorías). Sin id, se crea uno nuevo; los "
        "grupos que no se envían se borran, salvo el último, que no se puede quitar.",
    )
    name: str = Field(max_length=60, description="Nombre del grupo, hasta 60 caracteres. No puede repetirse.", examples=["Novatos"])
    from_grade: Grade = Field(
        description="Primer grado del grupo. El primer grupo empieza en `kup_10` y cada uno empieza después del anterior."
    )
    poomsae_min_gold: PoomsaeScoreValue | None = Field(
        default=None,
        description="Puntaje mínimo de poomsae para que el único inscrito de una categoría del grupo lleve oro: de 0 a 10, "
        "con hasta 4 decimales. Nulo o sin enviar: sin mínimo. Oro, plata y bronce no pueden ir de menor a mayor.",
        examples=[7.5],
    )
    poomsae_min_silver: PoomsaeScoreValue | None = Field(
        default=None, description="Igual que `poomsae_min_gold`, para la plata.", examples=[7.0]
    )
    poomsae_min_bronze: PoomsaeScoreValue | None = Field(
        default=None, description="Igual que `poomsae_min_gold`, para el bronce.", examples=[6.5]
    )


class WeightLimitsInput(BaseModel):
    male: list[WeightKg] = Field(
        max_length=30,
        description="Límites superiores masculinos en kg (con un decimal como máximo), de menor a mayor, sin repetir y "
        "hasta 30. Vacía: una sola división "
        "con todos los pesos.",
        examples=[[48, 55, 63, 73]],
    )
    female: list[WeightKg] = Field(
        max_length=30, description="Igual que `male`, para las divisiones femeninas.", examples=[[44, 49, 55, 63]]
    )


class AgeDivisionInput(BaseModel):
    id: int | None = Field(
        default=None,
        description="Id de una división que ya existe, para conservarla (y sus categorías). Sin id, se crea una nueva; las "
        "que no se envían se borran.",
    )
    name: str = Field(
        max_length=60,
        description="Nombre de la división, hasta 60 caracteres. No puede repetirse ni llamarse Festival.",
        examples=["Junior"],
    )
    from_age: int = Field(
        le=120,
        description="Edad mínima (por año de nacimiento), hasta 120. La primera división empieza en 10, justo después "
        "de Festival, y cada una empieza después de la anterior.",
        examples=[15],
    )
    weight_limits: WeightLimitsInput = Field(description="Divisiones de peso por género.")


class CategoryStructureUpdate(BaseModel):
    __doc__ = "Estructura completa de categorías de un torneo, sin Festival (que es fijo y no se envía)."

    grade_groups: list[GradeGroupInput] = Field(description="Grupos de grado, de menor a mayor.")
    age_divisions: list[AgeDivisionInput] = Field(description="Divisiones de edad después de Festival, de menor a mayor.")


class CategoryPreview(BaseModel):
    discipline: Discipline = Field(description="Modalidad de la categoría.")
    grade_group_name: str | None = Field(description="Grupo de grado. Es nulo en Festival, que no se divide por grado.")
    gender: Gender = Field(description="Género de la categoría.")
    age_label: str = Field(description="División de edad.", examples=["Junior"])
    weight_label: str = Field(description="División de peso.", examples=["48.1–55 kg"])


class CategoryStructureResult(CategoryStructureRead):
    categories: list[CategoryPreview] = Field(
        description="Las categorías que corresponden a la estructura (con `validate_only=true`, las que quedarían)."
    )
