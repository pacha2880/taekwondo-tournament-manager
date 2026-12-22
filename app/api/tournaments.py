from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_TOURNAMENTS, errors
from app.auth import ADMIN_ONLY, OPTIONAL_TOKEN, is_admin_request
from app.database import commit_and_refresh, get_db
from app.models import Tournament
from app.schemas.base import Int4
from app.schemas.results import CategoryPodiumRead, ClubRankingRead
from app.schemas.tournaments import TournamentCreate, TournamentRead, TournamentStartRead, TournamentUpdate
from app.services import results, tournaments
from app.services.access import get_tournament_with_results_or_404, get_visible_or_404

router = APIRouter(prefix="/api/v1/tournaments", tags=[TAG_TOURNAMENTS])


@router.post(
    "",
    response_model=TournamentRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Crear un torneo",
    description="Crea un torneo en estado `draft` (en preparación: todavía no admite inscripciones). Nace con la estructura de categorías "
    "de la Copa Diamante y todas sus categorías ya creadas (ver `GET /tournaments/{id}/category-structure`), y con 2 "
    "áreas de competición: «Área 1» (`#1E88E5`) y «Área 2» (`#43A047`). "
    "Requiere token.",
    responses=errors(auth=True),
)
def create_tournament(payload: TournamentCreate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, tournaments.create_tournament(db, payload))


@router.get(
    "",
    response_model=list[TournamentRead],
    summary="Listar torneos",
    description="Devuelve los torneos, del más reciente al más antiguo. Es público, pero sin token no incluye los "
    "torneos en preparación (`draft`); con token los devuelve todos.",
    responses=errors(auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def list_tournaments(is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    return tournaments.list_tournaments(db, is_admin)


@router.get(
    "/{tournament_id}",
    response_model=TournamentRead,
    summary="Obtener un torneo",
    description="Devuelve un torneo por su id. Es público, pero un torneo en preparación (`draft`) solo existe "
    "para quien manda token: sin token responde 404.",
    responses=errors({404: "El torneo no existe (o está en preparación y no se envió token)."}, auth=True),
    openapi_extra=OPTIONAL_TOKEN,
)
def get_tournament(tournament_id: Int4, is_admin: bool = Depends(is_admin_request), db: Session = Depends(get_db)):
    return get_visible_or_404(db, Tournament, tournament_id, is_admin)


@router.get(
    "/{tournament_id}/podiums",
    response_model=list[CategoryPodiumRead],
    summary="Podios de un torneo",
    description="Devuelve el podio de cada categoría que no es Festival (también las sin inscritos, con todo `null`), en el "
    "orden de `GET /categories`; cada entrada trae `category_id` y `category_name`. Festival no entra al podio (en el "
    "evento todos llevan oro) y cada niño suma `points_festival` al ranking. "
    "Es público, sin token. Cada medalla es el atleta (id, nombre y club) o `null` mientras no se define: el podio "
    "se define al terminar la final. `without_fight` es `true` si el oro es un campeón sin pelea (ver `docs/API.md`). Las categorías de poomsae traen oro, plata y bronce por puntaje, con los mínimos de su grupo de grado si hay un solo inscrito, y `without_fight` siempre `false`. Un torneo en "
    "preparación (`draft`) responde 404; antes de empezar (`registration_open`, `weigh_in`) responde 409.",
    responses=errors({404: "El torneo no existe (o está en preparación).", 409: "El torneo todavía no empezó."}),
)
def list_tournament_podiums(tournament_id: Int4, db: Session = Depends(get_db)):
    return results.list_podiums(db, get_tournament_with_results_or_404(db, tournament_id, is_admin=False))


@router.get(
    "/{tournament_id}/ranking",
    response_model=list[ClubRankingRead],
    summary="Ranking de clubes de un torneo",
    description="Devuelve el ranking de clubes, calculado al pedirlo con los puntos del torneo (`points_gold`, "
    "`points_silver`, `points_bronze`, `points_without_fight`, `points_festival`). Es público, sin token. Cada oro, "
    "plata y bronce suma los puntos de su medalla al club del atleta; solo el único inscrito de una categoría sin "
    "llave suma `points_without_fight` y no cuenta como oro; cada niño inscrito en una categoría Festival suma "
    "`points_festival`; las medallas de poomsae suman con los mismos puntos y cuentan como oro, plata y bronce. Sin campeón nadie suma, y las medallas que todavía no se definen no suman: el ranking crece "
    "con el torneo y al finalizar queda el definitivo. Solo trae los clubes con algún punto, medalla o niño de Festival, ordenados por "
    "`points`, después oros, platas, bronces y nombre del club. Un torneo en preparación (`draft`) responde 404; "
    "antes de empezar (`registration_open`, `weigh_in`) responde 409.",
    responses=errors({404: "El torneo no existe (o está en preparación).", 409: "El torneo todavía no empezó."}),
)
def get_tournament_ranking(tournament_id: Int4, db: Session = Depends(get_db)):
    return results.club_ranking(db, get_tournament_with_results_or_404(db, tournament_id, is_admin=False))


@router.patch(
    "/{tournament_id}",
    response_model=TournamentRead,
    dependencies=ADMIN_ONLY,
    summary="Actualizar un torneo",
    description="Modifica solo los campos que se envían (nombre, fecha, lugar, fecha límite de inscripción, puntos "
    "del ranking u hora estimada de los combates). El estado no se cambia acá: ver `open-registration`, `close-registration`, `start` y `finish`. "
    "Los puntos del ranking (`points_*`, enteros de 0 a 1000) solo se cambian con el torneo en `draft` (409 en otro "
    "estado) y no admiten `null` (422). La fecha límite "
    "(`registration_deadline`) solo se puede cambiar en `draft` o `registration_open` (409 en otro estado, incluido "
    "`weigh_in`); debe ser futura (422), llevar zona horaria y caer antes del día del torneo, contando el día en UTC "
    "(422; con el torneo en `draft` o `registration_open` tampoco se puede mover la fecha del torneo a ese día o "
    "antes); `null` la borra, pero solo en `draft` (422 con las inscripciones abiertas). Con atletas inscritos, la "
    "fecha del torneo no puede pasar a otro año (409): la edad de cada atleta se cuenta por el año del torneo. La hora "
    "de inicio de los combates (`matches_start_at`, con zona horaria) se cambia hasta iniciar el torneo y `null` la "
    "borra; la duración de cada combate (`match_duration_minutes`, de 1 a 60) y el plazo para corregir un combate "
    "(`correction_window_minutes`, de 1 a 240), solo en `draft` (409 en otro estado). "
    "Requiere token.",
    responses=errors(
        {
            404: "El torneo no existe.",
            409: "La fecha límite solo se cambia en `draft` o `registration_open`; los puntos, la duración de los "
            "combates y el plazo de correcciones, solo en `draft`; la hora de inicio de los combates, hasta iniciar; con inscritos, la fecha no "
            "pasa a otro año.",
        },
        auth=True,
    ),
)
def update_tournament(tournament_id: Int4, payload: TournamentUpdate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, tournaments.update_tournament(db, tournament_id, payload))


@router.post(
    "/{tournament_id}/open-registration",
    response_model=TournamentRead,
    dependencies=ADMIN_ONLY,
    summary="Abrir las inscripciones",
    description="Pasa el torneo de `draft` a `registration_open`. Exige que ya tenga una fecha límite de "
    "inscripción futura (`registration_deadline`); al vencer, el torneo pasa solo a `weigh_in`. Requiere token.",
    responses=errors(
        {
            404: "El torneo no existe.",
            409: "El torneo no está en `draft`, o no tiene una fecha límite de inscripción futura.",
        },
        auth=True,
    ),
)
def open_registration(tournament_id: Int4, db: Session = Depends(get_db)):
    return commit_and_refresh(db, tournaments.open_registration(db, tournament_id))


@router.post(
    "/{tournament_id}/close-registration",
    response_model=TournamentRead,
    dependencies=ADMIN_ONLY,
    summary="Pasar a Pesaje",
    description="Cierra las inscripciones antes de la fecha límite: la fecha límite pasa a ser ahora y el torneo "
    "queda en `weigh_in`. Solo desde `registration_open`; es irreversible. Requiere token.",
    responses=errors(
        {404: "El torneo no existe.", 409: "Las inscripciones no están abiertas (o ya vencieron)."}, auth=True
    ),
)
def close_registration(tournament_id: Int4, db: Session = Depends(get_db)):
    return commit_and_refresh(db, tournaments.close_registration(db, tournament_id))


@router.post(
    "/{tournament_id}/start",
    response_model=TournamentStartRead,
    dependencies=ADMIN_ONLY,
    summary="Iniciar un torneo",
    description="Pasa el torneo de `weigh_in` a `in_progress`: se cargan los resultados. "
    "Cierra el pesaje: las inscripciones en `pending` pasan a `no_show` (no se presentaron) y las que quedaron en "
    "`failed_first` o `second_allowed` pasan a `disqualified`; las demás no cambian. Después sortea las llaves de "
    "todas las categorías con 2 o más inscritos, salvo Festival (que no tiene llave), con los descalificados ya "
    "marcados: ganan sin pelear (`walkover`) los que los enfrentan. Después reparte los combates en la cola de las áreas: "
    "cada categoría pelea entera en su área (las sin área se reparten solas, equilibrando la cantidad de combates) y, "
    "dentro del área, van por fase de la llave, de la primera ronda a las finales; los pases directos y los combates "
    "que ya nacen terminados no entran a la cola. La respuesta suma `not_weighed_in`, los que "
    "quedaron en `no_show` con este inicio, ordenados por categoría y nombre. Es irreversible. Requiere token.",
    responses=errors({404: "El torneo no existe.", 409: "El torneo no está en `weigh_in`."}, auth=True),
)
def start_tournament(tournament_id: Int4, db: Session = Depends(get_db)):
    tournament, not_weighed_in = tournaments.start_tournament(db, tournament_id)
    started = TournamentRead.model_validate(commit_and_refresh(db, tournament)).model_dump()
    return TournamentStartRead(**started, not_weighed_in=not_weighed_in)


@router.post(
    "/{tournament_id}/finish",
    response_model=TournamentRead,
    dependencies=ADMIN_ONLY,
    summary="Finalizar un torneo",
    description="Pasa el torneo de `in_progress` a `finished`: sus resultados quedan como definitivos. Exige que "
    "no queden combates por jugar: toda llave terminada, también las de exhibición. Festival no tiene llave y no lo impide. También exige a cada competidor de poomsae el puntaje o la marca de ausente (409 «Faltan puntajes de poomsae en: …»). Es irreversible. Requiere token.",
    responses=errors(
        {404: "El torneo no existe.", 409: "El torneo no está en curso, quedan combates por jugar o faltan puntajes de poomsae."}, auth=True
    ),
)
def finish_tournament(tournament_id: Int4, db: Session = Depends(get_db)):
    return commit_and_refresh(db, tournaments.finish_tournament(db, tournament_id))
