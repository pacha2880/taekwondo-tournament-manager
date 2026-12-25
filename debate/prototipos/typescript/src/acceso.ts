import { jwtVerify, errors } from "jose";
import type { Client } from "pg";
import { Fault, unauthorized } from "./falla";

const SKEW_SECONDS = 30;

export async function controlTable(db: Client, secret: string, admin: string, header: string | null): Promise<string> {
  const [scheme, ...rest] = (header ?? "").split(" ");
  if (scheme.toLowerCase() !== "bearer") throw unauthorized("No autenticado: falta el token de acceso");
  const { payload } = await jwtVerify(rest.join(" "), new TextEncoder().encode(secret), {
    algorithms: ["HS256"], clockTolerance: SKEW_SECONDS, requiredClaims: ["exp", "sub"],
  }).catch((why) => { throw unauthorized(why instanceof errors.JWTExpired ? "El token venció; inicia sesión de nuevo" : "Token inválido"); });
  const issuedLater = (payload.iat ?? 0) > Date.now() / 1000 + SKEW_SECONDS;
  if (typeof payload.sub !== "string" || payload.aud !== undefined || issuedLater) throw unauthorized();
  if (!payload.team && payload.sub === admin) return payload.sub;
  const { rows: [user] } = await db.query<{ is_active: boolean; allowed: boolean }>(
    `select u.is_active, coalesce(bool_or(r.role in ('ADMIN','CONTROL_TABLE')), false) as allowed
       from team_users u left join team_user_roles r on r.user_id=u.id where u.username=$1 group by u.id`, [payload.sub]);
  if (!user?.is_active) throw unauthorized();
  if (!user.allowed) throw new Fault(403, "No tienes permiso para esta acción");
  return payload.sub;
}
