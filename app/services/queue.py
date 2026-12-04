"""Cola de combates de cada área del día del evento (tablas de casos de la 0.11.0 en docs/BACKLOG.md).

Pendiente = combate de la cola con `status` `pending` y sin rounds; carga de un área = sus combates de la cola que no
terminaron. Cada función hace flush, no commit: lo hace quien llama.
"""

from sqlalchemy.orm import Session

from app.models import Area, Bracket, Category, Match, Tournament

# Con estas nace todo torneo (Abel: el club suele armar 2). La migración b2d7f4a91c38 repite los valores.
DEFAULT_AREAS = [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]


def add_default_areas(tournament: Tournament) -> None:
    tournament.areas = [Area(name=name, color=color) for name, color in DEFAULT_AREAS]


def distribute_matches(db: Session, tournament: Tournament) -> None:
    """Reparto al iniciar: arma la cola de cada área con los combates pendientes de las llaves recién sorteadas.

    Cada categoría pelea entera en su área; las que no tienen se asignan al área de menor carga, de la que más combates
    tiene a la que menos. Dentro del área, por `round_number`, después orden de categoría y después `slot`.
    """
    raise NotImplementedError


def enqueue_exhibition(db: Session, bracket: Bracket, area: Area | None) -> None:
    """Pone los combates de una llave de exhibición nueva al final de `area`, o del área de menor carga si es None."""
    raise NotImplementedError


def assign_category_areas(db: Session, categories: list[Category], area: Area | None) -> list[Category]:
    """Asigna `area` (o ninguna) a las categorías; con el torneo en curso, sus pendientes pasan al final de la nueva
    área en el mismo orden. Devuelve las categorías que cambiaron."""
    raise NotImplementedError


def move_match(db: Session, match: Match, area: Area) -> None:
    """Pasa un combate pendiente al final de la cola de `area` y deja contiguos los números de la cola que deja."""
    raise NotImplementedError


def reorder_queue(db: Session, area: Area, match_ids: list[int]) -> None:
    """Reemplaza de una vez el orden de los pendientes del área, con la fila del área bloqueada.

    `match_ids` tiene que ser exactamente los pendientes del área (si no, 422). Los que no son pendientes conservan su
    número; los pendientes ocupan los demás en el orden recibido.
    """
    raise NotImplementedError


def delete_area(db: Session, area: Area) -> None:
    """Borra el área. 409 si es la única del torneo o si tiene un combate en combate.

    Cada categoría (y cada llave de exhibición) con combates en el área pasa entera, en el mismo orden, al final del
    área de menor carga.
    """
    raise NotImplementedError
