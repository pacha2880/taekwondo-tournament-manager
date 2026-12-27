import { DurableObject } from "cloudflare:workers";
import SCHEMA from "./esquema.sql";

type Statement = { sql: string; params?: SqlStorageValue[] };
type Env = { FEDERACION: DurableObjectNamespace<Federacion> };

export class Federacion extends DurableObject<Env> {
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    ctx.storage.sql.exec("create table if not exists esquema (version INTEGER PRIMARY KEY) STRICT");
    if (!ctx.storage.sql.exec("select 1 from esquema").toArray().length) ctx.storage.transactionSync(() => {
      ctx.storage.sql.exec(SCHEMA);
      ctx.storage.sql.exec("insert into esquema values (1)");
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
    const base = env.FEDERACION.getByName(request.headers.get("x-test-base") ?? "unica");
    try {
      if (new URL(request.url).pathname === "/wipe") { await base.wipe(); return new Response(null, { status: 204 }); }
      const [, what, depth] = new URL(request.url).pathname.split("/");
      if (what === "mark" || what === "restore") { await base[what](Number(depth)); return new Response(null, { status: 204 }); }
      return Response.json(await base.run(await request.json<Statement[]>()));
    } catch (error) { return new Response(String(error instanceof Error ? error.message : error), { status: 409 }); }
  },
} satisfies ExportedHandler<Env>;
