import { DurableObject } from "cloudflare:workers";

const PUBLICAS = [
  /^\/api\/v1\/tournaments(\/\d+(\/(podiums|ranking|exhibition-brackets|live))?)?$/,
  /^\/api\/v1\/categories(\/\d+(\/(bracket|registrants))?)?$/,
  /^\/api\/v1\/exhibition-brackets\/\d+$/,
];
const RESPALDO_MS = 60_000, ESPERA_MS = 3_000, A_LA_VEZ = 3, DESCANSO_TRAS_FALLA_MS = 2_000;

export class Fotos extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("create table if not exists fotos(ruta text primary key, estado int, cuerpo text, hecha int)");
    this.fotos = new Map();
    for (const f of this.sql.exec("select * from fotos")) this.fotos.set(f.ruta, { ...f, sucia: true });
    this.cambios = 0; this.enCurso = new Map(); this.libres = A_LA_VEZ; this.fila = []; this.pantallas = new Map(); this.caidoHasta = 0;
  }
  async turno() { if (this.libres > 0) { this.libres--; return; } await new Promise((r) => this.fila.push(r)); }
  suelta() { const sig = this.fila.shift(); sig ? sig() : this.libres++; }
  revelar(ruta) {
    if (!this.enCurso.has(ruta)) this.enCurso.set(ruta, this.pedir(ruta).finally(() => this.enCurso.delete(ruta)));
    return this.enCurso.get(ruta);
  }
  async pedir(ruta) {
    await this.turno();
    const antes = this.fotos.get(ruta)?.marca ?? this.cambios;
    try {
      if (Date.now() < this.caidoHasta) return false;
      const r = await fetch(this.env.ORIGEN + ruta, { signal: AbortSignal.timeout(20_000) });
      const cuerpo = await r.text();
      if (r.status >= 500) throw new Error(r.status);
      const hecha = Date.now(), marca = this.fotos.get(ruta)?.marca ?? antes;
      this.fotos.set(ruta, { ruta, estado: r.status, cuerpo, hecha, marca, sucia: marca !== antes });
      this.sql.exec("insert or replace into fotos values (?,?,?,?)", ruta, r.status, cuerpo, hecha);
      return true;
    } catch { this.caidoHasta = Date.now() + DESCANSO_TRAS_FALLA_MS; return false; } finally { this.suelta(); }
  }
  async leer(ruta) {
    let f = this.fotos.get(ruta);
    const edad = f ? Date.now() - f.hecha : Infinity;
    if (this.env.MODO === "ttl") { if (edad > 2000) await this.revelar(ruta); }
    else if (!f || f.sucia) await Promise.race([this.revelar(ruta), f ? new Promise((r) => setTimeout(r, ESPERA_MS)) : new Promise(() => {})]);
    else if (edad > RESPALDO_MS) this.ctx.waitUntil(this.revelar(ruta));
    f = this.fotos.get(ruta);
    if (!f) return new Response('{"detail":"El servidor no responde y todavía no hay una foto"}', { status: 503 });
    return new Response(f.cuerpo, { status: f.estado, headers: { "content-type": "application/json", "x-foto-edad-ms": String(Date.now() - f.hecha), "x-foto-vieja": String(!!f.sucia) } });
  }
  async cambio({ categorias = [], todo = false }) {
    this.cambios++;
    for (const f of this.fotos.values()) {
      const c = f.ruta.match(/^\/api\/v1\/categories\/(\d+)/)?.[1];
      if (todo || !c || categorias.includes(Number(c))) { f.sucia = true; f.marca = this.cambios; }
    }
    for (const id of this.pantallas.keys()) this.ctx.waitUntil(this.repartir(id));
  }
  async repartir(id) {
    const ruta = `/api/v1/tournaments/${id}/live`, antes = this.fotos.get(ruta)?.cuerpo;
    await this.revelar(ruta);
    const f = this.fotos.get(ruta);
    if (f?.sucia && Date.now() > this.caidoHasta) return this.repartir(id);
    if (!f || f.cuerpo === antes) return;
    const trama = new TextEncoder().encode(`event: snapshot\ndata: ${f.cuerpo}\n\n`);
    for (const w of this.pantallas.get(id)) w.write(trama).catch(() => this.pantallas.get(id).delete(w));
  }
  async pantalla(id) {
    const primera = await (await this.leer(`/api/v1/tournaments/${id}/live`)).text();
    const { readable, writable } = new TransformStream(undefined, { highWaterMark: 64 });
    const w = writable.getWriter();
    if (!this.pantallas.has(id)) this.pantallas.set(id, new Set());
    this.pantallas.get(id).add(w);
    w.closed.catch(() => this.pantallas.get(id).delete(w));
    w.write(new TextEncoder().encode(`retry: 3000\n\nevent: snapshot\ndata: ${primera}\n\n`)).catch(() => {});
    return new Response(readable, { headers: { "content-type": "text/event-stream", "cache-control": "no-cache" } });
  }
  async pagina(id) {
    const rutas = [`/api/v1/tournaments/${id}`, `/api/v1/categories?tournament_id=${id}&has_registrants=true`];
    const [torneo, categorias] = await Promise.all(rutas.map((r) => this.leer(r).then((x) => x.json())));
    const llaves = await Promise.all(categorias.filter((c) => c.has_bracket).map((c) => this.leer(`/api/v1/categories/${c.id}/bracket`).then((x) => x.json())));
    const resumen = llaves.map((l) => ({ category_id: l.category_id, pendientes: l.matches.filter((m) => m.status === "pending").length, jugados: l.matches.filter((m) => m.status === "finished").length }));
    return Response.json({ torneo, categorias, resumen });
  }
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method === "POST") { await this.cambio(await request.json()); return new Response("ok"); }
    const pantalla = url.pathname.match(/^\/api\/v1\/tournaments\/(\d+)\/live\/stream$/);
    if (pantalla) return this.pantalla(pantalla[1]);
    const pagina = url.pathname.match(/^\/pagina\/(\d+)$/);
    if (pagina) return this.pagina(pagina[1]);
    return this.leer(url.pathname + url.search);
  }
}

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url);
    const fotos = env.FOTOS.getByName("publico", { locationHint: "enam" });
    if (request.method === "POST" && pathname === "/_cambio")
      return request.headers.get("x-secreto") === env.SECRETO ? fotos.fetch(request) : new Response(null, { status: 403 });
    if (request.method !== "GET" || request.headers.has("authorization")) return new Response(null, { status: 403 });
    if (!PUBLICAS.some((p) => p.test(pathname)) && !/^\/(pagina\/\d+|api\/v1\/tournaments\/\d+\/live\/stream)$/.test(pathname)) return new Response(null, { status: 404 });
    return fotos.fetch(request);
  },
};
