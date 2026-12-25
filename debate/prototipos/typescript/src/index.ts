import { OpenAPIHono, createRoute, z } from "@hono/zod-openapi";
import { Client } from "pg";
import { controlTable } from "./acceso";
import { insertRound, lockedBracketOf, lockedTournamentStatus, saveChangedMatches } from "./almacen";
import categoriesQuery from "./categorias.sql";
import { MatchId, RoundScoreCreate, errorsOf, readBody } from "./entrada";
import { Fault, refused } from "./falla";
import { recordRound } from "./reglas";

type Env = { Bindings: { DB: { connectionString: string }; SECRET_KEY: string; ADMIN_USERNAME?: string } };

const app = new OpenAPIHono<Env>();
const id = (description: string) => z.number().int().openapi({ description });
const RoundScoreRead = z.object({
  round_number: id("Número del round dentro del combate, desde 1."), red_points: id("Puntos del lado rojo en este round."),
  blue_points: id("Puntos del lado azul en este round."), id: id("Identificador del resultado del round."),
  match_id: id("Id del combate al que pertenece el round."), round_winner_id: z.number().int().nullable().openapi({ description: "Atleta que ganó el round: el del lado con más puntos." }),
}).openapi("RoundScoreRead");

export const createRound = createRoute({
  method: "post", path: "/api/v1/matches/{match_id}/rounds", operationId: "create_round_score", tags: ["Combates"],
  summary: "Cargar el resultado de un round",
  request: { params: MatchId, body: { required: true, content: { "application/json": { schema: RoundScoreCreate } } } },
  responses: { 201: { description: "Successful Response", content: { "application/json": { schema: RoundScoreRead } } } },
});
app.openAPIRegistry.registerPath(createRound);

async function withDatabase<T>(url: string, use: (db: Client) => Promise<T>): Promise<T> {
  const db = new Client({ connectionString: url });
  await db.connect();
  try { return await use(db); } finally { await db.end(); }
}

async function inTransaction<T>(db: Client, work: () => Promise<T>): Promise<T> {
  await db.query("begin");
  try {
    const result = await work();
    await db.query("commit");
    return result;
  } catch (error) {
    await db.query("rollback");
    throw error;
  }
}

app.post("/api/v1/matches/:match_id/rounds", async (c) => {
  const read = await readBody(c.req.raw);
  if ("broken" in read) throw new Fault(422, read.broken);
  return withDatabase(c.env.DB.connectionString, async (db) => {
    const username = await controlTable(db, c.env.SECRET_KEY, c.env.ADMIN_USERNAME ?? "admin", c.req.header("authorization") ?? null);
    const params = MatchId.safeParse(c.req.param()), body = RoundScoreCreate.safeParse(read.body);
    if (!params.success || !body.success) throw new Fault(422, [...errorsOf("path", c.req.param(), params.error), ...errorsOf("body", read.body, body.error)]);
    const { match_id } = params.data, { round_number, red_points, blue_points } = body.data;
    const saved = await inTransaction(db, async (): Promise<z.infer<typeof RoundScoreRead>> => {
      const status = await lockedTournamentStatus(db, match_id);
      if (status === undefined) throw new Fault(404, "Combate no encontrado");
      if (status !== "IN_PROGRESS") throw new Fault(409, "Solo se pueden cargar resultados con el torneo en curso");
      const bracket = await lockedBracketOf(db, match_id), before = structuredClone(bracket);
      before.matches.forEach((match, at) => { match.outcome = bracket.matches[at].outcome; });
      const result = recordRound(bracket, bracket.matches.findIndex((match) => match.id === match_id), round_number, { red: red_points, blue: blue_points });
      if ("why" in result) throw refused(result);
      const roundId = await insertRound(db, match_id, round_number, red_points, blue_points, result.roundWinner, username);
      await saveChangedMatches(db, before, bracket);
      return { round_number, red_points, blue_points, id: roundId, match_id, round_winner_id: result.roundWinner };
    });
    return c.json(saved, 201);
  });
});

app.get("/api/v1/categories", (c) => withDatabase(c.env.DB.connectionString, async (db) => {
  const { rows } = await db.query(categoriesQuery, [Number(c.req.query("tournament_id")), c.req.query("has_registrants") === "true"]);
  return c.json(rows);
}));
app.get("/health", (c) => c.text("ok"));
app.doc31("/openapi.json", { openapi: "3.1.0", info: { title: "Torneos", version: "0" } });

app.onError((error, c) => {
  if (!(error instanceof Fault)) { console.error(error); return c.text("Internal Server Error", 500); }
  return c.json({ detail: error.detail }, error.status, error.status === 401 ? { "WWW-Authenticate": "Bearer" } : undefined);
});
export default app;
