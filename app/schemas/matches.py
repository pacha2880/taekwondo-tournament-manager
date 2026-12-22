import datetime

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from app.models import MatchPhase, MatchStatus, WinMethod
from app.schemas.base import Int4, Int4Id, OrmRead, StoredUtc, name_up_to, no_repeats

ExhibitionName = name_up_to(60)


class ExhibitionBracketCreate(BaseModel):
    athlete_ids: list[Int4Id] = Field(
        min_length=2,
        description="Ids de los atletas de la llave: 2 o más, sin repetir. Todos tienen que ser campeones sin pelea del torneo.",
    )
    name: ExhibitionName | None = Field(
        default=None,
        description="Nombre de la llave. Si no se envía, es «Exhibición N» (N: las llaves de exhibición del torneo más una).",
        examples=["Exhibición 1"],
    )
    area_id: Int4Id | None = Field(
        default=None,
        description="Área a cuya cola van los combates de la llave, al final. Si no se envía, al final del área con "
        "menos combates pendientes.",
    )

    _check_athletes = field_validator("athlete_ids")(no_repeats("Un atleta no puede repetirse en la llave"))


class RoundScoreCreate(BaseModel):
    round_number: Int4Id = Field(
        description="Número del round que se está cargando: el siguiente al último guardado (1 si no hay ninguno).",
        examples=[1],
    )
    red_points: Int4 = Field(description="Puntos del lado rojo en este round.", examples=[12])
    blue_points: Int4 = Field(description="Puntos del lado azul en este round.", examples=[5])


class ForfeitCreate(BaseModel):
    athlete_id: Int4Id = Field(
        description="Id del atleta que no se presenta al combate: tiene que ser uno de sus dos lados.", examples=[12]
    )
    win_method: WinMethod = Field(
        default=WinMethod.WITHDRAWAL,
        description="Motivo: `withdrawal` (por defecto: no se presentó, se lesionó o abandonó) o `disqualification` "
        "(lo marca la mesa). `points` no se admite (422).",
    )

    @field_validator("win_method")
    @classmethod
    def _not_points(cls, value: WinMethod) -> WinMethod:
        if value == WinMethod.POINTS:
            raise ValueError("Un retiro o una descalificación no es una victoria por puntos")
        return value


class RoundScoreRead(RoundScoreCreate, OrmRead):
    id: int = Field(description="Identificador del resultado del round.")
    match_id: int = Field(description="Id del combate al que pertenece el round.")
    round_number: int = Field(description="Número del round dentro del combate, desde 1.", examples=[1])
    round_winner_id: int | None = Field(description="Atleta que ganó el round: el del lado con más puntos.")


class MatchRead(OrmRead):
    id: int = Field(description="Identificador del combate.")
    round_number: int = Field(
        description="Ronda de la llave a la que pertenece el combate: 1 es la primera y la última es la final."
    )
    slot: int = Field(description="Posición del combate dentro de su ronda, desde 0, de arriba hacia abajo.")
    athlete_red_id: int | None = Field(
        description="Id del atleta del lado rojo. Es nulo si todavía no se definió (espera a un combate anterior) "
        "o si el combate es un pase directo y este lado queda vacío."
    )
    athlete_red_name: str | None = Field(default=None, description="Nombre del atleta del lado rojo.")
    athlete_blue_id: int | None = Field(
        description="Id del atleta del lado azul. Es nulo si todavía no se definió o si es un pase directo."
    )
    athlete_blue_name: str | None = Field(default=None, description="Nombre del atleta del lado azul.")
    athlete_red_disqualified: bool = Field(
        default=False,
        description="`true` si el atleta del lado rojo está descalificado (por peso o por no presentarse al pesaje). "
        "Es `false` si el lado está vacío.",
    )
    athlete_blue_disqualified: bool = Field(
        default=False,
        description="`true` si el atleta del lado azul está descalificado (por peso o por no presentarse al pesaje). "
        "Es `false` si el lado está vacío.",
    )
    winner_id: int | None = Field(
        description="Id del ganador del combate. Es nulo mientras no termine; en un pase directo, es el atleta que pasa."
    )
    winner_name: str | None = Field(default=None, description="Nombre del ganador del combate.")
    next_match_id: int | None = Field(
        description="Id del combate de la siguiente ronda al que avanza el ganador. Es nulo en la final."
    )
    forfeited_athlete_id: int | None = Field(
        default=None,
        description="Id del atleta que se fue del combate (no se presentó, se lesionó, abandonó o lo descalificó la mesa), "
        "registrado con `POST /matches/{id}/forfeit`. Es nulo salvo en un `walkover` por retiro y en un `finished` por "
        "abandono con rounds cargados; en un `walkover` automático (rival descalificado o sin rival) también es nulo.",
    )
    status: MatchStatus = Field(
        description="Estado del combate: `pending` (por jugar o esperando a sus atletas), `bye` (pase directo), "
        "`finished` (jugado), `walkover` (ganado sin pelear: el rival está descalificado, no tiene atleta o no se "
        "presentó; el ganador avanza) o `no_contest` (sin combate: nadie para pelear, no hay ganador y nadie avanza)."
    )
    round_scores: list[RoundScoreRead] = Field(description="Resultado de cada round cargado, en orden.")
    in_combat: bool = Field(
        default=False,
        description="`true` mientras el combate se está peleando: `status` `pending` con al menos un round cargado. "
        "Es un dato derivado, no un estado ni una fase: lo prende el primer round cargado y se apaga cuando el combate "
        "termina (cualquier otro `status`).",
    )
    area_id: int | None = Field(
        default=None,
        description="Id del área donde se pelea. Es nulo en los pases directos y en los combates que no entraron a la "
        "cola (los que ya nacieron terminados).",
    )
    queue_position: int | None = Field(
        default=None,
        description="Número del combate en la cola de su área, desde 1. Es nulo sin área.",
    )
    phase: MatchPhase | None = Field(
        default=None,
        description="Fase en la cola: `pending`, `called` (llamado a la mesa de inspección) o `ready` (los dos lados "
        "inspeccionados). «En combate» es `status` `pending` con rounds. Es nula en un combate terminado (cualquier "
        "otro `status`): la fase solo tiene sentido mientras no terminó.",
    )
    red_inspected: bool = Field(default=False, description="Si el lado rojo ya pasó la mesa de inspección.")
    blue_inspected: bool = Field(default=False, description="Si el lado azul ya pasó la mesa de inspección.")
    finished_at: StoredUtc | None = Field(
        default=None,
        description="Hora real de fin, en UTC: al cargar el round que decidió el combate o el retiro. Es nula mientras "
        "no termina y en los pases directos, `walkover` automáticos y `no_contest`.",
    )
    win_method: WinMethod | None = Field(
        default=None,
        description="Motivo de la victoria: `points`, `withdrawal` (el rival no se presentó, se lesionó o abandonó) o "
        "`disqualification` (lo marca la mesa). Es nulo mientras no termina y en los pases directos, `walkover` "
        "automáticos y `no_contest`.",
    )


class ScheduledMatchRead(MatchRead):
    __doc__ = (
        "Combate de la cola con lo que hace falta para mostrarlo solo: llave, clubes, área y hora estimada. Sin datos\n"
        "sensibles (es público)."
    )

    bracket_id: int = Field(description="Id de la llave del combate.")
    category_id: int | None = Field(description="Id de la categoría. Es nulo en un combate de exhibición.")
    bracket_name: str = Field(
        description="Nombre de la categoría (su `name`) o de la llave de exhibición.",
        examples=["Principiantes · Cadete · Masculino · 37.1–41 kg"],
    )
    bracket_rounds: int = Field(
        description="Cantidad de rondas de la llave: el combate es la final si `round_number` es igual a esto, la "
        "semifinal si es uno menos."
    )
    rounds_to_win: int = Field(description="Rounds que hay que ganar para ganar el combate.")
    athlete_red_club_name: str | None = Field(default=None, description="Club del atleta del lado rojo.")
    athlete_blue_club_name: str | None = Field(default=None, description="Club del atleta del lado azul.")
    area_name: str | None = Field(default=None, description="Nombre del área. Es nulo sin área.")
    area_color: str | None = Field(default=None, description="Color del área, `#RRGGBB`. Es nulo sin área.")
    estimated_start_at: AwareDatetime | None = Field(
        default=None,
        description="Hora estimada de inicio, en UTC, calculada al leer: la hora real de fin del último combate "
        "terminado del área (o la hora de inicio de los combates si no hay) más la duración de cada combate no "
        "terminado que va antes en la cola. Es nula sin hora de inicio de los combates, sin área o si ya terminó.",
    )


class MatchMove(BaseModel):
    area_id: Int4Id = Field(description="Id del área de destino, del mismo torneo. El combate va al final de su cola.")


class MatchInspectionUpdate(BaseModel):
    red_inspected: bool | None = Field(
        default=None, description="Marca (o desmarca) al lado rojo como inspeccionado. Si no se envía, no cambia."
    )
    blue_inspected: bool | None = Field(
        default=None, description="Marca (o desmarca) al lado azul como inspeccionado. Si no se envía, no cambia."
    )


class BracketRead(OrmRead):
    id: int = Field(description="Identificador de la llave.")
    category_id: int | None = Field(
        description="Id de la categoría a la que pertenece la llave. Es nulo en una llave de exhibición."
    )
    tournament_id: int = Field(description="Id del torneo al que pertenece la llave.")
    name: str | None = Field(description="Nombre de la llave. Solo lo tienen las de exhibición; en las de categoría es nulo.")
    size: int = Field(
        description="Cantidad de lugares de la llave: la potencia de 2 igual o mayor al número de inscritos. "
        "Los lugares que sobran se resuelven con pases directos.",
        examples=[8],
    )
    generated_at: datetime.datetime = Field(description="Fecha y hora (UTC) en que se sorteó la llave.")
    matches: list[MatchRead] = Field(description="Todos los combates de todas las rondas.")


class CorrectedRound(BaseModel):
    red_points: Int4 = Field(description="Puntos del lado rojo en el round.", examples=[8])
    blue_points: Int4 = Field(description="Puntos del lado azul en el round.", examples=[5])


class MatchCorrectionCreate(BaseModel):
    __doc__ = "Resultado nuevo y completo de un combate ya cargado: reemplaza al anterior."

    round_scores: list[CorrectedRound] = Field(
        max_length=20, description="Todos los rounds, en orden (se numeran desde 1). Ninguno puede empatar."
    )
    win_method: WinMethod = Field(
        default=WinMethod.POINTS,
        description="`points`: el ganador sale de los rounds. `withdrawal` o `disqualification`: el ganador es "
        "`winner_id` y los rounds pueden ser menos (incluso ninguno).",
    )
    winner_id: Int4Id | None = Field(
        default=None,
        description="Ganador, uno de los dos lados. Obligatorio salvo con `points`; con `points`, si se envía, tiene que "
        "coincidir con el que sale de los rounds.",
    )


class MatchResultSnapshot(BaseModel):
    status: MatchStatus = Field(description="Estado del combate.")
    winner_id: int | None = Field(description="Ganador.")
    win_method: WinMethod | None = Field(description="Motivo de la victoria.")
    forfeited_athlete_id: int | None = Field(description="Quien se retiró, abandonó o fue descalificado por la mesa (`walkover` por retiro, o `finished` por abandono con rounds).")
    round_scores: list[RoundScoreCreate] = Field(description="Rounds, en orden.")


class MatchCorrectionRead(OrmRead):
    id: int = Field(description="Identificador de la corrección.")
    match_id: int = Field(description="Id del combate corregido.")
    corrected_by: str = Field(description="Usuario que corrigió.")
    corrected_at: StoredUtc = Field(description="Cuándo, en UTC.")
    previous: MatchResultSnapshot = Field(description="El resultado de justo antes de esta corrección.")
