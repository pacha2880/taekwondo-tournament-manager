import type { Rejection } from "./reglas";

export class Fault extends Error {
  constructor(readonly status: 400 | 401 | 403 | 404 | 409 | 422, readonly detail: unknown) { super(String(detail)); }
}
export const unauthorized = (detail = "Token inválido") => new Fault(401, detail);

export function refused(rejection: Rejection): Fault {
  switch (rejection.why) {
    case "already_finished": return new Fault(409, "El combate ya está finalizado");
    case "not_fought": return new Fault(409, "Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds");
    case "without_both_athletes": return new Fault(400, "El combate todavía no tiene ambos atletas definidos");
    case "round_out_of_order": return new Fault(409, `El round que sigue es el ${rejection.expected}, no el ${rejection.sent}; recargá el combate`);
    case "tied_round": return new Fault(422, "Un round no puede terminar en empate");
  }
}
