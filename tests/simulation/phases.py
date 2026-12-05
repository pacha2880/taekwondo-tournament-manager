"""Fases del combate (llamar, inspeccionar, deshacer) y hora real de fin: acciones al azar e invariantes (0.11.0).

Las reglas salen de la tabla «Fases del combate e inspección» del backlog, no del código de la app.
"""

CALL_RATE = 0.6
UNDO_CALL_RATE = 0.2
FINAL_STATUSES = ("bye", "finished", "walkover", "no_contest")
PHASE_RANK = {"pending": 0, "called": 1, "ready": 2}


def exercise(api, rng, match: dict) -> None:
    """Prueba las acciones de fase sobre un combate pendiente con sus dos atletas y deja el combate llamado, listo o
    como estaba, al azar. Todavía no tiene rounds."""
    path = f"/matches/{match['id']}"
    if api.get(path)["phase"] != "pending":  # un retiro deshecho conserva la fase (F13)
        return
    inspection = {"red_inspected": False, "blue_inspected": False}
    if rng.random() >= CALL_RATE:
        api.call("PUT", f"{path}/inspection", expected=409, json={"red_inspected": True})  # F8: sin llamar
        api.call("DELETE", f"{path}/call", expected=409)  # F9: sin llamado que deshacer
        return
    called = api.post(f"{path}/call")
    assert called["phase"] == "called" and not called["red_inspected"] and not called["blue_inspected"], f"F2: llamar dejó {called['phase']}"
    api.post(f"{path}/call", expected=409)  # F4: ya llamado
    for _ in range(rng.randint(0, 3)):
        marks = {key: rng.random() < 0.6 for key in rng.sample(list(inspection), rng.randint(0, 2))}
        inspection.update(marks)
        read = api.call("PUT", f"{path}/inspection", json=marks)
        expected = "ready" if all(inspection.values()) else "called"
        got = (read["phase"], read["red_inspected"], read["blue_inspected"])
        assert got == (expected, inspection["red_inspected"], inspection["blue_inspected"]), f"F5/F6/F7: marcas {marks} dieron {got}, debería ser {expected}"
    if rng.random() < UNDO_CALL_RATE:
        undone = api.call("DELETE", f"{path}/call")
        assert (undone["phase"], undone["red_inspected"], undone["blue_inspected"]) == ("pending", False, False), "F9: deshacer el llamado no limpió la fase"


def check_phases(bracket: dict, seen: dict) -> None:
    """Invariantes de fase y de hora real de fin de todos los combates de la llave. `seen` guarda la última fase de
    cada combate con rounds: sin deshacer no puede retroceder."""
    for match in bracket["matches"]:
        who = f"combate {match['id']} ({match['status']})"
        phase, red, blue = match["phase"], match["red_inspected"], match["blue_inspected"]
        if match["status"] in FINAL_STATUSES:
            assert phase is None, f"F13: {who} terminado con fase {phase}"
        else:
            assert phase in PHASE_RANK, f"F1: {who} con fase {phase}"
            assert (phase == "ready") == (red and blue) or phase == "pending", f"F6: {who} en {phase} con marcas rojo={red} azul={blue}"
            assert phase != "pending" or not (red or blue), f"F9: {who} pendiente con marcas de inspección"
            assert phase == "pending" or (match["athlete_red_id"] and match["athlete_blue_id"]), f"F3: {who} llamado sin sus dos atletas"
            if match["round_scores"]:
                assert PHASE_RANK[phase] >= seen.get(match["id"], 0), f"F10: la fase de {who} retrocedió con rounds cargados"
                seen[match["id"]] = PHASE_RANK[phase]
        decided = match["status"] == "finished" or (match["status"] == "walkover" and match["forfeited_athlete_id"] is not None)
        assert (match["finished_at"] is not None) == decided, f"H11: {who} con finished_at={match['finished_at']}"
