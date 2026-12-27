import { DurableObject } from "cloudflare:workers";
import SCHEMA from "./esquema.sql";
import { whoSent } from "./acceso";
import { MatchId, RoundScoreCreate, errorsOf, readBody } from "./entrada";
import { Fault } from "./falla";
import { record } from "./juego";

type Statement = { sql: string; params?: SqlStorageValue[] };
type Env = { FEDERACION: DurableObjectNamespace<Federacion>; CLAVE: string; PYTHON: string; BASE: string };

async function answering(work: () => Promise<Response>): Promise<Response> {
  try { return await work(); } catch (error) {
    if (!(error instanceof Fault)) throw error;
    return Response.json({ detail: error.detail }, { status: error.status, headers: error.status === 401 ? { "WWW-Authenticate": "Bearer" } : {} });
  }
}

export class Federacion extends DurableObject<Env> {
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    ctx.storage.sql.exec("create table if not exists esquema (version INTEGER PRIMARY KEY) STRICT");
    if (!ctx.storage.sql.exec("select 1 from esquema").toArray().length) ctx.storage.transactionSync(() => {
      ctx.storage.sql.exec(SCHEMA);
      ctx.storage.sql.exec("insert into esquema values (1)");
    });
  }

  fetch(request: Request): Promise<Response> {
    return answering(async () => {
      const read = await readBody(request);
      if ("broken" in read) throw new Fault(422, read.broken);
      const path = { match_id: new URL(request.url).pathname.split("/")[4] }, params = MatchId.safeParse(path), body = RoundScoreCreate.safeParse(read.body);
      if (!params.success || !body.success) throw new Fault(422, [...errorsOf("path", path, params.error), ...errorsOf("body", read.body, body.error)]);
      const now = request.headers.get("x-test-now");
      return Response.json(record(this.ctx.storage, { ...params.data, ...body.data }, request.headers.get("x-quien") ?? "", request.headers.has("x-equipo"), now ? new Date(now) : new Date()), { status: 201 });
    });
  }

  run(statements: Statement[]) {
    const { storage } = this.ctx;
    return storage.transactionSync(() => statements.map(({ sql, params = [] }) => {
      const cursor = storage.sql.exec(sql, ...params), rows = [...cursor.raw()];
      return { columns: cursor.columnNames, rows, ...storage.sql.exec("select changes() as changes, last_insert_rowid() as last").one() };
    }));
  }

  #saved: Record<string, SqlStorageValue[][]>[] = [];

  tables() {
    return this.ctx.storage.sql.exec<{ name: string }>("select name from sqlite_master where type = 'table' and sql like '%STRICT%' and name <> 'esquema' union all select 'sqlite_sequence'").toArray().map(({ name }) => name);
  }

  mark(depth: number) {
    this.#saved.length = depth;
    this.#saved.push(Object.fromEntries(this.tables().map((name) => [name, [...this.ctx.storage.sql.exec(`select * from ${name}`).raw()]])));
  }

  restore(depth: number) {
    const before = this.#saved[depth];
    this.wipe();
    this.ctx.storage.transactionSync(() => {
      const { sql } = this.ctx.storage;
      sql.exec("pragma defer_foreign_keys = on");
      sql.exec("delete from sqlite_sequence");
      for (const [name, rows] of Object.entries(before)) for (const row of rows) sql.exec(`insert into ${name} values (${row.map(() => "?")})`, ...row);
    });
  }

  wipe() {
    const { sql, } = this.ctx.storage;
    this.ctx.storage.transactionSync(() => {
      sql.exec('pragma defer_foreign_keys = on');
      for (const { name } of sql.exec<{ name: string }>("select name from sqlite_master where type = 'table' and sql like '%STRICT%' and name <> 'esquema'").toArray()) sql.exec(`delete from ${name}`);
      sql.exec("delete from sqlite_sequence");
    });
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const path = new URL(request.url).pathname;
    if (request.method === "POST" && /^\/api\/v1\/matches\/[^/]+\/rounds$/.test(path)) return answering(async () => {
      const { sub, team } = await whoSent(env.CLAVE, request.headers.get("authorization")), inner = new Request(request);
      inner.headers.set("x-quien", sub);
      if (team) inner.headers.set("x-equipo", "1"); else inner.headers.delete("x-equipo");
      const answer = await env.FEDERACION.getByName(env.BASE).fetch(inner);
      console.log("ts", answer.status);
      return answer;
    });
    if (path === "/health" || path.startsWith("/api") || path === "/openapi.json") return fetch(env.PYTHON + path + new URL(request.url).search, { method: request.method, headers: request.headers, body: request.body, redirect: "manual" });
    const base = env.FEDERACION.getByName(request.headers.get("x-test-base") ?? "unica");
    try {
      if (new URL(request.url).pathname === "/wipe") { await base.wipe(); return new Response(null, { status: 204 }); }
      const [, what, depth] = new URL(request.url).pathname.split("/");
      if (what === "mark" || what === "restore") { await base[what](Number(depth)); return new Response(null, { status: 204 }); }
      return Response.json(await base.run(await request.json<Statement[]>()));
    } catch (error) { return new Response(String(error instanceof Error ? error.message : error), { status: 409 }); }
  },
} satisfies ExportedHandler<Env>;
