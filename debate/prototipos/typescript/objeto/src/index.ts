import { DurableObject } from "cloudflare:workers";
import { whoSent } from "./acceso";
import { CATEGORIAS, HISTORIA, INSCRIPCIONES, LLAVE } from "./consultas";
import { MatchId, RoundScoreCreate, errorsOf, readBody } from "./entrada";
import { Fault } from "./falla";
import { record } from "./juego";

type Env = { FEDERACION: DurableObjectNamespace<Federacion>; CLAVE: string };

function readQuery(url: URL): [string, ...number[]] | null {
  const tournament = Number(url.searchParams.get("tournament_id") ?? 0), [, what, id, more] = url.pathname.replace(/^\/|\/$/g, "").split("/");
  if (what === "categories" && more === "bracket") return [LLAVE, Number(id)];
  if (what === "categories" && !id) return [CATEGORIAS, tournament, Number(url.searchParams.get("has_registrants") === "true")];
  if (what === "registrations") return [INSCRIPCIONES, tournament];
  if (what === "historia") return [HISTORIA];
  return null;
}

async function answering(work: () => Promise<Response>): Promise<Response> {
  try { return await work(); } catch (error) {
    if (!(error instanceof Fault)) { console.error(error); return new Response("Internal Server Error", { status: 500 }); }
    return Response.json({ detail: error.detail }, { status: error.status, headers: error.status === 401 ? { "WWW-Authenticate": "Bearer" } : {} });
  }
}

export class Federacion extends DurableObject<Env> {
  fetch(request: Request): Promise<Response> {
    return answering(async () => {
      const url = new URL(request.url), { storage } = this.ctx, [, what, id, more] = url.pathname.replace(/^\/|\/$/g, "").split("/");
      if (what === "importar") {
        const statements = await request.json<string[]>();
        storage.transactionSync(() => { for (const statement of statements) storage.sql.exec(statement); });
        return new Response(`${storage.sql.databaseSize} bytes`);
      }
      if (what === "volcar") return Response.json([...storage.sql.exec(`select * from ${id.replace(/[^a-z_]/g, "")} order by 1`).raw()]);
      if (what === "matches" && more === "rounds") {
        const read = await readBody(request);
        if ("broken" in read) throw new Fault(422, read.broken);
        const path = { match_id: id }, params = MatchId.safeParse(path), body = RoundScoreCreate.safeParse(read.body);
        if (!params.success || !body.success) throw new Fault(422, [...errorsOf("path", path, params.error), ...errorsOf("body", read.body, body.error)]);
        return Response.json(record(storage, { ...params.data, ...body.data }, request.headers.get("x-quien") ?? "", request.headers.has("x-equipo")), { status: 201 });
      }
      const query = readQuery(url);
      if (!query) return new Response("no existe", { status: 404 });
      const row = storage.sql.exec<{ j: string }>(query[0], ...query.slice(1) as number[]).toArray()[0];
      if (!row) throw new Fault(404, "Categoría no encontrada");
      return new Response(row.j, { headers: { "Content-Type": "application/json" } });
    });
  }
}

export default {
  fetch(request: Request, env: Env): Promise<Response> {
    return answering(async () => {
      const path = new URL(request.url).pathname;
      if (path === "/nada") return new Response("ok");
      const federation = env.FEDERACION.get(env.FEDERACION.idFromName("unica"), { locationHint: "enam" });
      if (!path.endsWith("/rounds")) return federation.fetch(request);
      const { sub, team } = await whoSent(env.CLAVE, request.headers.get("authorization")), inner = new Request(request);
      inner.headers.set("x-quien", sub);
      if (team) inner.headers.set("x-equipo", "1"); else inner.headers.delete("x-equipo");
      return federation.fetch(inner);
    });
  },
} satisfies ExportedHandler<Env>;
