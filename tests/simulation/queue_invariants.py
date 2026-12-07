"""Oráculo de la cola de áreas (0.11.0): funciones puras sobre el JSON de la API, sin importar `app`.

Las reglas salen de las tablas «Reparto al iniciar», «Áreas y su borrado», «Área de cada categoría» y «Mover y
reordenar» de `docs/BACKLOG.md`. Códigos: `Q1` cada combate pendiente está en una sola cola y los pases directos en
ninguna, `Q2` los números de un área son 1..n sin huecos, `Q3` la cola respeta la fase de la llave, `Q4` cada categoría
pelea entera en su área tras el reparto, `Q5` mover, reordenar, reasignar y borrar dejan lo que dice la tabla.
"""

FINAL = {"bye", "finished", "walkover", "no_contest"}


def is_pending(match: dict) -> bool:
    return match["status"] == "pending" and not match["round_scores"]


def is_in_combat(match: dict) -> bool:
    return match["status"] == "pending" and bool(match["round_scores"])


def ids(queue: list[dict]) -> list[int]:
    return [m["id"] for m in queue]


def check_queues(queues: dict[int, list[dict]]) -> None:
    """Q1 (sin repetidos, sin pases directos) y Q2 (números contiguos, `area_id` igual al del área)."""
    seen: dict[int, int] = {}
    for area_id, queue in queues.items():
        positions = [m["queue_position"] for m in queue]
        assert positions == list(range(1, len(queue) + 1)), f"Q2: la cola del área {area_id} tiene números {positions}"
        for match in queue:
            assert match["area_id"] == area_id, f"Q2: el combate {match['id']} está en la cola {area_id} y dice área {match['area_id']}"
            assert match["status"] != "bye", f"Q1: el pase directo {match['id']} está en la cola del área {area_id}"
            assert match["id"] not in seen, f"Q1: el combate {match['id']} está en las áreas {seen[match['id']]} y {area_id}"
            seen[match["id"]] = area_id


def check_every_pending_is_queued(matches: list[dict], queues: dict[int, list[dict]]) -> None:
    """Q1, con datos frescos: todo combate pendiente está en una cola."""
    queued = {m["id"] for queue in queues.values() for m in queue}
    lost = [m["id"] for m in matches if m["status"] == "pending" and m["id"] not in queued]
    assert not lost, f"Q1: combates pendientes fuera de toda cola: {lost}"


def check_phase_order(area_id: int, queue: list[dict], category_order: dict[int, int]) -> None:
    """Q3: recién repartida, la cola va por ronda, después orden de categoría y después `slot`."""
    keys = [(m["round_number"], category_order[m["category_id"]], m["slot"]) for m in queue]
    assert keys == sorted(keys), f"Q3: la cola del área {area_id} no va por fase de la llave: {keys}"


def check_categories_whole(queues: dict[int, list[dict]], category_areas: dict[int, int | None]) -> None:
    """Q4: recién repartida, cada categoría con combates en cola tiene área y todos sus combates están en ella."""
    for area_id, queue in queues.items():
        for match in queue:
            assert category_areas[match["category_id"]] == area_id, (
                f"Q4: el combate {match['id']} de la categoría {match['category_id']} está en el área {area_id} y la categoría "
                f"dice {category_areas[match['category_id']]}"
            )


def _snapshot(queues: dict[int, list[dict]]) -> dict[int, list[int]]:
    return {area_id: ids(queue) for area_id, queue in queues.items()}


def expected_move(queues: dict[int, list[dict]], match_id: int, destination: int) -> dict[int, list[int]]:
    """Mover: el combate sale de su cola y va al final de la del destino (que puede ser la misma)."""
    result = {area_id: [i for i in order if i != match_id] for area_id, order in _snapshot(queues).items()}
    result[destination].append(match_id)
    return result


def expected_reorder(queue: list[dict], new_order: list[int]) -> list[int]:
    """Reordenar: los no pendientes conservan su número y los pendientes ocupan los demás en el orden enviado."""
    slots = [i for i, m in enumerate(queue) if is_pending(m)]
    result = ids(queue)
    for slot, match_id in zip(slots, new_order):
        result[slot] = match_id
    return result


def expected_assign(queues: dict[int, list[dict]], category_id: int, category_area: int | None, target: int) -> dict[int, list[int]]:
    """Asignar un área a una categoría con el torneo en curso: sus pendientes de otras áreas pasan al final del
    destino, en el orden de su cola (por área y número). Si ya tenía esa área, no cambia nada."""
    result = _snapshot(queues)
    if category_area == target:
        return result
    moved = [
        m["id"]
        for area_id in sorted(queues)
        if area_id != target
        for m in queues[area_id]
        if m["category_id"] == category_id and is_pending(m)
    ]
    result = {area_id: [i for i in order if i not in moved] for area_id, order in result.items()}
    result[target] += moved
    return result


def expected_delete(queues: dict[int, list[dict]], area_id: int) -> dict[int, list[int]]:
    """Borrar un área: cada llave con pendientes en ella (en el orden de su primer pendiente) pasa entera al final del
    área de menor carga (empate: menor id); los terminados se van sin área."""
    result = {other: ids(queue) for other, queue in queues.items() if other != area_id}
    load = {other: sum(is_pending(m) for m in queues[other]) for other in result}
    groups: dict[int, list[int]] = {}
    for match in queues[area_id]:
        if is_pending(match):
            groups.setdefault(match["bracket_id"], []).append(match["id"])
    for group in groups.values():
        target = min(load, key=lambda other: (load[other], other))
        result[target] += group
        load[target] += len(group)
    return result


def expected_distribution(
    counts: dict[int, int], category_order: dict[int, int], assigned: dict[int, int | None], area_ids: list[int]
) -> dict[int, int]:
    """Reparto al iniciar de las categorías sin área: de la que más combates tiene a la que menos (empate: orden de
    `GET /categories`), cada una al área de menor carga (empate: menor id). `counts` son los combates que entran a la
    cola de cada categoría con llave; la carga de cada área parte de las categorías que el admin ya le asignó."""
    load = {area_id: 0 for area_id in area_ids}
    for category_id, count in counts.items():
        if assigned.get(category_id) is not None:
            load[assigned[category_id]] += count
    result = {}
    for category_id in sorted((c for c in counts if assigned.get(c) is None), key=lambda c: (-counts[c], category_order[c])):
        target = min(load, key=lambda area_id: (load[area_id], area_id))
        result[category_id] = target
        load[target] += counts[category_id]
    return result
