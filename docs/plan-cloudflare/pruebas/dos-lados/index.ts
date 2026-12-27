import { DurableObject } from "cloudflare:workers";
import { playEverything, rows } from "./partida";
export class Federacion extends DurableObject {
  load(statements: string[]) { this.ctx.storage.transactionSync(() => { for (const s of statements) this.ctx.storage.sql.exec(s); }); }
  async play() {
    const { turns, seen } = playEverything(this.ctx.storage, 5);
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(JSON.stringify([seen, rows(this.ctx.storage)])));
    return `${turns} rounds ${[...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("")}\n`;
  }
}
export default { async fetch(request: Request, env: { F: DurableObjectNamespace<Federacion> }) {
  const base = env.F.getByName("x");
  if (request.method === "POST") { await base.load(await request.json()); return new Response("ok\n"); }
  return new Response(await base.play());
} };
