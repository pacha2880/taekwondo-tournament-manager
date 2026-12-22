from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api_docs import TAG_REGISTRATIONS, errors
from app.auth import ADMIN_ONLY, WEIGH_IN
from app.database import commit_and_refresh, get_db
from app.models import Athlete, WeighInStatus
from app.schemas.base import Int4
from app.schemas.registrations import RegistrationCategoryUpdate, RegistrationCreate, RegistrationRead, WeighInCreate
from app.services import registrations, weigh_in
from app.services.access import get_or_404

router = APIRouter(prefix="/api/v1/registrations", tags=[TAG_REGISTRATIONS])


@router.post(
    "",
    response_model=RegistrationRead,
    status_code=201,
    dependencies=ADMIN_ONLY,
    summary="Inscribir un atleta en una categoría",
    description="Reglas: el torneo debe estar en `registration_open` o `weigh_in` (409); el género del atleta debe coincidir con el de la categoría (422); su peso debe estar dentro de `min_weight`/`max_weight` si la categoría los define (422); su edad (año del torneo menos año de nacimiento) debe estar entre `min_age` y `max_age` y, si la categoría tiene grupo de grado, su grado debe pertenecer al grupo (422); no puede inscribirse dos veces en la misma categoría (409) ni en otra categoría de la misma modalidad del torneo (409). Requiere token.",
    responses=errors({404: "El atleta o la categoría no existe.", 409: "Las inscripciones no están abiertas, o el atleta ya está inscrito en esa categoría o en otra de la misma modalidad del torneo."}, auth=True),
)
def create_registration(payload: RegistrationCreate, db: Session = Depends(get_db)):
    athlete = get_or_404(db, Athlete, payload.athlete_id)
    return commit_and_refresh(db, registrations.register_athlete(db, athlete, payload.category_id))


@router.get(
    "",
    response_model=list[RegistrationRead],
    dependencies=WEIGH_IN,
    summary="Listar inscripciones",
    description="Devuelve las inscripciones con los datos del atleta y de la categoría, en el orden en que se hicieron. Con `category_id` devuelve solo las de esa categoría y con `tournament_id` solo las de ese torneo; si se envían ambos, se aplican los dos filtros. Incluye fecha de nacimiento y peso de los atletas, por eso requiere token con el rol de pesaje (`weigh_in`) o admin.",
    responses=errors(auth=True),
)
def list_registrations(
    category_id: Int4 | None = None, tournament_id: Int4 | None = None, db: Session = Depends(get_db)
):
    return registrations.list_registrations(db, category_id, tournament_id)


@router.patch(
    "/{registration_id}",
    response_model=RegistrationRead,
    dependencies=ADMIN_ONLY,
    summary="Cambiar una inscripción de categoría",
    description="Pasa la inscripción a otra categoría del mismo torneo (422 si es de otro, o si es de otra modalidad) donde el atleta encaje (422). Solo con el torneo en `registration_open` o `weigh_in` (409 en otro estado). El pesaje vuelve a `pending` y se borran los pesos (en Festival y poomsae, `not_required`); con la misma categoría no cambia nada. Requiere token de admin.",
    responses=errors({404: "La inscripción o la categoría no existe.", 409: "El torneo no admite correcciones: ya inició o está en preparación."}, auth=True),
)
def update_registration_category(registration_id: Int4, payload: RegistrationCategoryUpdate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, registrations.change_category(db, registration_id, payload.category_id))


@router.delete(
    "/{registration_id}",
    status_code=204,
    dependencies=ADMIN_ONLY,
    summary="Retirar a un atleta de una categoría",
    description="Borra la inscripción, con pesaje cargado o sin él. Solo mientras el torneo está en `registration_open` o `weigh_in`; en otro estado responde 409. Requiere token.",
    responses=errors({404: "La inscripción no existe.", 409: "Las inscripciones no están abiertas."}, auth=True),
)
def delete_registration(registration_id: Int4, db: Session = Depends(get_db)):
    registrations.withdraw_registration(db, registration_id)
    db.commit()


@router.post(
    "/{registration_id}/weigh-in",
    response_model=RegistrationRead,
    dependencies=WEIGH_IN,
    summary="Cargar el peso de un atleta",
    description="Con la inscripción en `pending` guarda el primer peso (un decimal como máximo, 422 si no); si entra en la categoría pasa a `cleared` y si no, a `failed_first` (queda esperando la decisión del pesaje). Con la inscripción en `second_allowed` guarda el segundo peso; si entra pasa a `cleared` y si no, a `disqualified`. Que el atleta no entre no es un error: responde 200 y el estado lo dice. Solo con el torneo en `weigh_in`; en otro estado de la inscripción, o en Festival o poomsae (no se pesan), responde 409. Requiere token con el rol de pesaje (`weigh_in`) o admin.",
    responses=errors({404: "La inscripción no existe.", 409: "El torneo no está en pesaje, la inscripción no admite un peso en su estado actual o es de Festival o poomsae."}, auth=True),
)
def record_weigh_in(registration_id: Int4, payload: WeighInCreate, db: Session = Depends(get_db)):
    return commit_and_refresh(db, weigh_in.record_weight(db, registration_id, payload.weight_kg))


@router.post(
    "/{registration_id}/second-weigh-in",
    response_model=RegistrationRead,
    dependencies=WEIGH_IN,
    summary="Habilitar el segundo pesaje",
    description="Pasa la inscripción de `failed_first` a `second_allowed`, para que se pueda cargar un segundo peso. Solo con el torneo en `weigh_in`; desde cualquier otro estado de la inscripción, o en Festival o poomsae, responde 409. Requiere token con el rol de pesaje (`weigh_in`) o admin.",
    responses=errors({404: "La inscripción no existe.", 409: "El torneo no está en pesaje, la inscripción no está en `failed_first` o es de Festival o poomsae."}, auth=True),
)
def allow_second_weigh_in(registration_id: Int4, db: Session = Depends(get_db)):
    return commit_and_refresh(db, weigh_in.decide_failed_weigh_in(db, registration_id, WeighInStatus.SECOND_ALLOWED))


@router.post(
    "/{registration_id}/disqualify",
    response_model=RegistrationRead,
    dependencies=WEIGH_IN,
    summary="Descalificar a un atleta por peso",
    description="Pasa la inscripción de `failed_first` a `disqualified`. Solo con el torneo en `weigh_in`; desde cualquier otro estado de la inscripción, o en Festival o poomsae, responde 409. Requiere token con el rol de pesaje (`weigh_in`) o admin.",
    responses=errors({404: "La inscripción no existe.", 409: "El torneo no está en pesaje, la inscripción no está en `failed_first` o es de Festival o poomsae."}, auth=True),
)
def disqualify_for_weight(registration_id: Int4, db: Session = Depends(get_db)):
    return commit_and_refresh(db, weigh_in.decide_failed_weigh_in(db, registration_id, WeighInStatus.DISQUALIFIED))


@router.delete(
    "/{registration_id}/weigh-in",
    response_model=RegistrationRead,
    dependencies=WEIGH_IN,
    summary="Borrar el pesaje de un atleta",
    description="Para corregir un error de carga: vuelve la inscripción a `pending` y borra los dos pesos. Sobre una inscripción ya en `pending` no cambia nada. Solo con el torneo en `weigh_in`; en Festival o poomsae responde 409. Requiere token con el rol de pesaje (`weigh_in`) o admin.",
    responses=errors({404: "La inscripción no existe.", 409: "El torneo no está en pesaje o la inscripción es de Festival."}, auth=True),
)
def clear_weigh_in(registration_id: Int4, db: Session = Depends(get_db)):
    return commit_and_refresh(db, weigh_in.clear_weigh_in(db, registration_id))
