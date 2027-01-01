import datetime

from pydantic import BaseModel, Field

from app.schemas.base import StoredUtc
from app.schemas.matches import ScheduledMatchRead


class PodiumAthleteRead(BaseModel):
    __doc__ = "Atleta de un podio, solo con datos públicos: sin CI, fecha de nacimiento ni peso."

    id: int = Field(description="Id del atleta.")
    name: str = Field(description="Nombre del atleta.", examples=["Mateo Quispe Mamani"])
    club_id: int = Field(description="Id del club del atleta.")
    club_name: str = Field(description="Nombre del club del atleta.", examples=["Dojang Central"])


class CategoryPodiumRead(BaseModel):
    category_id: int = Field(description="Id de la categoría.")
    category_name: str = Field(
        description="Nombre completo de la categoría.", examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"]
    )
    gold: PodiumAthleteRead | None = Field(description="Campeón de la categoría. Es nulo mientras no se define.")
    silver: PodiumAthleteRead | None = Field(
        description="Quien perdió la final; si su rival se retiró, quien se retiró conserva la plata. Si no llegó rival a "
        "la final, quien perdió con el campeón en su semifinal (peleando o porque se retiró). Es nulo mientras no se define o si no hubo nadie."
    )
    bronze: PodiumAthleteRead | None = Field(
        description="Único bronce: quien perdió peleando con el campeón en su semifinal, si no es la plata; si no, quien "
        "perdió peleando la otra semifinal; si nadie perdió peleando una semifinal, quien se retiró en una. Los descalificados "
        "no llevan medalla. Es "
        "nulo si no hay semifinal, no se define o no hay nadie que cumpla."
    )
    without_fight: bool = Field(
        description="`true` si el oro es el único inscrito habilitado de una categoría sin llave, o el campeón de una "
        "llave cuyas victorias fueron todas pases directos o walkovers automáticos (ni peleó ni ganó por retiro). "
        "Define quién es candidato a exhibición. Siempre `false` en poomsae."
    )


class ClubRankingRead(BaseModel):
    club_id: int = Field(description="Id del club.")
    club_name: str = Field(description="Nombre del club.", examples=["Dojang Central"])
    points: int = Field(description="Puntos del club, con la tabla de puntos del torneo (`points_*`).")
    gold: int = Field(
        description="Oros del club: campeones de una llave, aunque hayan ganado por descalificados, y los de poomsae."
    )
    silver: int = Field(description="Platas del club.")
    bronze: int = Field(description="Bronces del club.")
    without_fight: int = Field(description="Únicos inscritos del club en una categoría sin llave (no cuentan como oro).")
    festival: int = Field(description="Niños del club inscritos en categorías Festival.")


class ExhibitionCandidateRead(PodiumAthleteRead):
    category_id: int = Field(description="Id de la categoría en la que el atleta es campeón sin pelea.")
    category_name: str = Field(description="Nombre completo de esa categoría.")
    exhibition_brackets: int = Field(description="En cuántas llaves de exhibición del torneo está el atleta.")


class AwardPlaceRead(BaseModel):
    __doc__ = "Lugar de un competidor para la premiación. Sin CI, fecha de nacimiento ni peso."

    registration_id: int = Field(description="Id de la inscripción.")
    athlete_id: int = Field(description="Id del atleta.")
    athlete_name: str = Field(description="Nombre del atleta.")
    club_name: str = Field(description="Club del atleta.")
    category_id: int = Field(description="Id de la categoría.")
    category_name: str = Field(description="Nombre de la categoría.")
    place_min: int | None = Field(
        description="Mejor lugar posible: 1, 2, 3… Nulo mientras sigue compitiendo, si quedó descalificado en el pesaje, "
        "si es el único inscrito de poomsae y no llegó al mínimo de ninguna medalla, o en Festival.",
        examples=[5],
    )
    place_max: int | None = Field(
        description="Peor lugar posible: igual a `place_min` si el lugar es único; en un rango como 5–8, `place_min` 5 "
        "y `place_max` 8.",
        examples=[8],
    )
    award_delivered: bool = Field(description="Si ya recibió lo suyo (medalla o certificado).")
    award_delivered_at: StoredUtc | None = Field(description="Cuándo se marcó entregado, en UTC.")
    award_delivered_by: str | None = Field(description="Quién lo marcó entregado.")


class ScoresheetRead(BaseModel):
    __doc__ = "Datos para imprimir el acta de una categoría: la API no genera el documento."

    tournament_name: str = Field(description="Nombre del torneo.")
    tournament_date: datetime.date = Field(description="Fecha del torneo.")
    tournament_location: str = Field(description="Lugar del torneo.")
    category_id: int = Field(description="Id de la categoría.")
    category_name: str = Field(description="Nombre de la categoría.")
    area_name: str | None = Field(description="Área donde pelea la categoría. Nula sin área.")
    matches: list[ScheduledMatchRead] = Field(
        description="Combates de la llave por ronda y posición, con rounds, ganador y motivo. Vacía sin llave."
    )
    places: list[AwardPlaceRead] = Field(description="Lugar de cada inscrito, como en la premiación.")
