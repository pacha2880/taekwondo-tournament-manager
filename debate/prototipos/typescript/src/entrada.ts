import { z } from "@hono/zod-openapi";

const INT4_MAX = 2_147_483_647;
type Problem = { type: string; msg: string; ctx?: Record<string, unknown> };
const WHOLE = "Tiene que ser un número entero";
const MISSING: Problem = { type: "missing", msg: "Falta este campo" };

function wholeNumber(value: unknown): number | bigint | Problem {
  switch (typeof value) {
    case "boolean": return Number(value);
    case "number":
      if (!Number.isFinite(value)) return { type: "finite_number", msg: "Tiene que ser un número" };
      return Number.isInteger(value) ? value : { type: "int_from_float", msg: WHOLE };
    case "string": {
      const found = /^([+-]?)(\d+(?:_\d+)*)(?:\.0+)?$/.exec(value.trim());
      return found ? BigInt(found[2].replaceAll("_", "")) * (found[1] === "-" ? -1n : 1n) : { type: "int_parsing", msg: WHOLE };
    }
    case "undefined": return MISSING;
    default: return { type: "int_type", msg: WHOLE };
  }
}

function int4(min: number, description: string, example?: number) {
  return z.unknown().transform((value, context): number => {
    const number = wholeNumber(value);
    const problem: Problem | null = typeof number === "object" ? number
      : number > INT4_MAX ? { type: "less_than_equal", msg: `Tiene que ser ${INT4_MAX} o menos`, ctx: { le: INT4_MAX } }
      : number < min ? { type: "greater_than_equal", msg: `Tiene que ser ${min} o más`, ctx: { ge: min } } : null;
    if (problem === null) return Number(number);
    context.addIssue({ code: "custom", message: problem.msg, params: problem });
    return z.NEVER;
  }).openapi({ type: "integer", minimum: min, maximum: INT4_MAX, description, ...(example === undefined ? {} : { example }) });
}

export const MatchId = z.object({ match_id: int4(-INT4_MAX - 1, "Id del combate.") });
export const RoundScoreCreate = z.object({
  round_number: int4(1, "Número del round que se está cargando: el siguiente al último guardado (1 si no hay ninguno).", 1),
  red_points: int4(-INT4_MAX - 1, "Puntos del lado rojo en este round.", 12),
  blue_points: int4(-INT4_MAX - 1, "Puntos del lado azul en este round.", 5),
}).openapi("RoundScoreCreate");

export function errorsOf(where: "path" | "body", sent: unknown, error: z.ZodError | undefined): object[] {
  if (where === "body" && (sent === undefined || sent === null)) return [{ type: "missing", loc: ["body"], msg: "Falta el cuerpo de la petición", input: null }];
  return (error?.issues ?? []).map((issue) => {
    if (issue.code !== "custom") return { type: "model_attributes_type", loc: [where], msg: "Tiene que ser un objeto JSON", input: sent };
    const problem = issue.params as Problem, field = issue.path[0] as string;
    const input = problem.type === "missing" ? sent : (sent as Record<string, unknown>)[field];
    return { type: problem.type, loc: [where, field], msg: problem.msg, input, ...(problem.ctx && { ctx: problem.ctx }) };
  });
}

export async function readBody(request: Request): Promise<{ body: unknown } | { broken: object[] }> {
  const text = await request.text();
  if (text === "") return { body: undefined };
  const kind = (request.headers.get("content-type") ?? "").split(";")[0].trim().toLowerCase();
  if (!/^application\/(json|.*\+json)$/.test(kind)) return { body: text };
  try {
    return { body: JSON.parse(text) };
  } catch (error) {
    const at = Number(/position (\d+)/.exec(String(error))?.[1] ?? 0);
    return { broken: [{ type: "json_invalid", loc: ["body", at], msg: "El cuerpo no es un JSON válido", input: {}, ctx: { error: "Expecting value" } }] };
  }
}
