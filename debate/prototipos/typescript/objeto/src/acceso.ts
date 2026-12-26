import { jwtVerify, errors } from "jose";
import { unauthorized } from "./falla";

const SKEW_SECONDS = 30;

export async function whoSent(secret: string, header: string | null): Promise<{ sub: string; team: boolean }> {
  const [scheme, ...rest] = (header ?? "").split(" ");
  if (scheme.toLowerCase() !== "bearer") throw unauthorized("No autenticado: falta el token de acceso");
  const { payload } = await jwtVerify(rest.join(" "), new TextEncoder().encode(secret), {
    algorithms: ["HS256"], clockTolerance: SKEW_SECONDS, requiredClaims: ["exp", "sub"],
  }).catch((why) => { throw unauthorized(why instanceof errors.JWTExpired ? "El token venció; inicia sesión de nuevo" : "Token inválido"); });
  if (typeof payload.sub !== "string") throw unauthorized();
  return { sub: payload.sub, team: Boolean(payload.team) };
}
