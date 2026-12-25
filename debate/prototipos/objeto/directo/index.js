// src/index.ts
import { DurableObject } from "cloudflare:workers";

// src/nucleo.ts
function winnerOf(o) {
  switch (o.kind) {
    case "bye":
    case "fought":
    case "automatic":
    case "abandoned":
    case "withdrawn":
      return o.winner;
    case "pending":
    case "no_contest":
      return null;
  }
}
function advance(t, at) {
  const m = t.matches[at], winner = winnerOf(m.outcome), next = t.matches[at - m.slot + (t.size >> m.round) + (m.slot >> 1)];
  if (winner === null || !next) return;
  if (m.slot % 2 === 0) next.red = winner;
  else next.blue = winner;
}
function resolvePendingWalkovers(t) {
  for (let at = t.size / 2; at < t.matches.length; at++) {
    const m = t.matches[at], first = at - m.slot - (t.size >> m.round - 1) + 2 * m.slot;
    const origins = [t.matches[first].outcome, t.matches[first + 1].outcome];
    if (m.outcome.kind !== "pending" || origins.some((o) => o.kind === "pending")) continue;
    const winners = origins.map(winnerOf).filter((w) => w !== null);
    if (winners.length === 2) continue;
    m.outcome = winners.length ? { kind: "automatic", winner: winners[0] } : { kind: "no_contest" };
    advance(t, at);
  }
}
function recordRound(t, at, number, points) {
  const m = t.matches[at];
  if (m.outcome.kind === "fought" || m.outcome.kind === "abandoned") return "AlreadyFinished";
  if (m.outcome.kind !== "pending") return "NotFought";
  if (m.red === null || m.blue === null) return "WithoutBothAthletes";
  if (number !== m.rounds.length + 1) return `RoundOutOfOrder { expected: ${m.rounds.length + 1}, sent: ${number} }`;
  if (points[0] === points[1]) return "TiedRound";
  m.rounds.push(points);
  const red = m.rounds.filter(([r, b]) => r > b).length, blue = m.rounds.length - red;
  if (Math.max(red, blue) >= t.roundsToWin) {
    m.outcome = { kind: "fought", winner: red > blue ? m.red : m.blue };
    advance(t, at);
    resolvePendingWalkovers(t);
  }
  return null;
}
function forfeit(t, at, gone, motive) {
  const m = t.matches[at];
  if (m.outcome.kind !== "pending") return "ForfeitNotPending";
  if (m.red === null || m.blue === null) return "WithoutBothAthletes";
  if (gone !== m.red && gone !== m.blue) return "NotASide";
  m.outcome = { kind: m.rounds.length ? "abandoned" : "withdrawn", winner: gone === m.red ? m.blue : m.red, gone, motive };
  advance(t, at);
  resolvePendingWalkovers(t);
  return null;
}

// src/index.ts
var FINAL = ["bye", "finished", "walkover", "no_contest"];
var MATCH_COLS = "id,bracket_id,round_number,slot,athlete_red_id,athlete_blue_id,winner_id,next_match_id,forfeited_athlete_id,status,area_id,queue_position,phase,red_inspected,blue_inspected,finished_at,win_method,result_recorded_by".split(",");
var TABLAS = {
  tournament: "id integer primary key,name,status,matches_start_at,match_duration_minutes",
  areas: "id integer primary key,name,color",
  categories: "id integer primary key,name,rounds_to_win",
  brackets: "id integer primary key,category_id,name,size,generated_at",
  matches: "id integer primary key,bracket_id,round_number,slot,athlete_red_id,athlete_blue_id,winner_id,next_match_id,forfeited_athlete_id,status,area_id,queue_position,phase,red_inspected,blue_inspected,finished_at,win_method,result_recorded_by,unique(bracket_id,round_number,slot)",
  round_scores: "id integer primary key,match_id,round_number,red_points,blue_points,round_winner_id,recorded_by,unique(match_id,round_number)",
  people: "id integer primary key,name,club",
  disqualified: "athlete_id,category_id,primary key(athlete_id,category_id)",
  team: "username text primary key,roles",
  pendientes: "n integer primary key autoincrement,fila text",
  ajustes: "k text primary key,v"
};
var MIGRACIONES = [
  (s) => {
    for (const [t, c] of Object.entries(TABLAS)) s.exec(`create table if not exists ${t}(${c})`);
    s.exec("create index if not exists rm on round_scores(match_id)");
  }
];
var DETALLE = {
  AlreadyFinished: [409, "El combate ya est\xE1 finalizado"],
  NotFought: [409, "Este combate no se pelea (pase directo, ganado sin pelear o sin combate): no admite rounds"],
  WithoutBothAthletes: [400, "El combate todav\xEDa no tiene ambos atletas definidos"],
  TiedRound: [422, "Un round no puede terminar en empate"],
  ForfeitNotPending: [409, "Solo se puede registrar el retiro en un combate pendiente"],
  NotASide: [422, "El atleta no es uno de los dos lados del combate"]
};
var json = (v, status = 200) => new Response(JSON.stringify(v), { status, headers: { "content-type": "application/json" } });
var utc = (t) => t ? t + "Z" : null;
var enc = new TextEncoder();
var Torneo = class extends DurableObject {
  sql = this.ctx.storage.sql;
  hechas = /* @__PURE__ */ new Map();
  pantallas = /* @__PURE__ */ new Set();
  areas = [];
  espejando = false;
  constructor(ctx, env) {
    super(ctx, env);
    this.sql.exec("create table if not exists esquema(v integer)");
    const v = this.sql.exec("select count(*) n from esquema").one().n;
    ctx.storage.transactionSync(() => {
      for (let i = v; i < MIGRACIONES.length; i++) {
        MIGRACIONES[i](this.sql);
        this.sql.exec("insert into esquema values(?)", i);
      }
    });
  }
  sembrar(d) {
    this.ctx.storage.transactionSync(() => {
      for (const [t, filas] of Object.entries(d)) {
        this.sql.exec(`delete from ${t}`);
        for (const f of filas) this.sql.exec(`insert into ${t}(${Object.keys(f)}) values(${Object.keys(f).map(() => "?")})`, ...Object.values(f));
      }
      this.sql.exec("delete from pendientes");
    });
    this.hechas.clear();
    return this.sql.databaseSize;
  }
  combates(donde, ...p) {
    const ms = this.sql.exec(`select m.*, b.category_id, c.name cname, b.name bname, b.size, coalesce(c.rounds_to_win,2) rtw, r.name rn, r.club rc, a.name an, a.club ac, w.name wn, ar.name arname, ar.color arcolor,
      exists(select 1 from disqualified d where d.category_id=b.category_id and d.athlete_id=m.athlete_red_id) rd, exists(select 1 from disqualified d where d.category_id=b.category_id and d.athlete_id=m.athlete_blue_id) bd
      from matches m join brackets b on b.id=m.bracket_id left join categories c on c.id=b.category_id left join people r on r.id=m.athlete_red_id left join people a on a.id=m.athlete_blue_id left join people w on w.id=m.winner_id left join areas ar on ar.id=m.area_id where ${donde}`, ...p).toArray();
    const rs = /* @__PURE__ */ new Map();
    for (const r of this.sql.exec(`select s.id,s.match_id,s.round_number,s.red_points,s.blue_points,s.round_winner_id from round_scores s join matches m on m.id=s.match_id where ${donde.split(" order by")[0]} order by s.round_number`, ...p)) (rs.get(r.match_id) ?? rs.set(r.match_id, []).get(r.match_id)).push(r);
    return ms.map((m) => ({ m, rounds: rs.get(m.id) ?? [] }));
  }
  leer({ m, rounds }) {
    return {
      id: m.id,
      round_number: m.round_number,
      slot: m.slot,
      athlete_red_id: m.athlete_red_id,
      athlete_red_name: m.rn,
      athlete_blue_id: m.athlete_blue_id,
      athlete_blue_name: m.an,
      athlete_red_disqualified: !!m.rd,
      athlete_blue_disqualified: !!m.bd,
      winner_id: m.winner_id,
      winner_name: m.wn,
      next_match_id: m.next_match_id,
      forfeited_athlete_id: m.forfeited_athlete_id,
      status: m.status,
      round_scores: rounds,
      in_combat: m.status === "pending" && rounds.length > 0,
      area_id: m.area_id,
      queue_position: m.queue_position,
      phase: FINAL.includes(m.status) ? null : m.phase,
      red_inspected: !!m.red_inspected,
      blue_inspected: !!m.blue_inspected,
      finished_at: utc(m.finished_at),
      win_method: m.win_method
    };
  }
  llave(cat) {
    const b = this.sql.exec("select * from brackets where category_id=?", cat).toArray()[0];
    if (!b) return null;
    return { id: b.id, category_id: b.category_id, tournament_id: this.torneo().id, name: b.name, size: b.size, generated_at: b.generated_at, matches: this.combates("m.bracket_id=? order by m.id", b.id).map((x) => this.leer(x)) };
  }
  torneo() {
    return this.sql.exec("select * from tournament").one();
  }
  tablero() {
    const t = this.torneo(), dur = t.match_duration_minutes * 6e4;
    const pend = this.combates("m.status='pending' and m.area_id is not null order by m.queue_position, m.id");
    const areas = this.sql.exec("select * from areas order by id").toArray().map((a) => {
      const fin = this.sql.exec("select max(finished_at) f from matches where area_id=? and status<>'pending'", a.id).one().f;
      const base = t.matches_start_at ? Date.parse((fin ?? t.matches_start_at) + "Z") : null, cola = fin ?? t.matches_start_at;
      const lista = pend.filter((x) => x.m.area_id === a.id).map((x, i) => ({
        ...this.leer(x),
        bracket_id: x.m.bracket_id,
        category_id: x.m.category_id,
        bracket_name: x.m.cname ?? x.m.bname,
        bracket_rounds: Math.log2(x.m.size),
        rounds_to_win: x.m.rtw,
        athlete_red_club_name: x.m.rc,
        athlete_blue_club_name: x.m.ac,
        area_name: a.name,
        area_color: a.color,
        estimated_start_at: base === null ? null : new Date(base + i * dur).toISOString().slice(0, 19) + (cola.includes(".") ? cola.slice(cola.indexOf(".")) : "") + "Z"
      }));
      const actual = lista.find((x) => x.in_combat) ?? null;
      return { id: a.id, name: a.name, color: a.color, current_match: actual, next_matches: lista.filter((x) => x !== actual) };
    });
    return { tournament_id: t.id, tournament_name: t.name, status: t.status, areas };
  }
  resumen() {
    return this.sql.exec("select b.category_id, sum(m.status='pending') pending, sum(m.status in ('finished','walkover')) played, count(*) matches from brackets b join matches m on m.bracket_id=b.id group by b.id order by b.category_id is null, b.category_id").toArray();
  }
  foto(clave, arma) {
    let c = this.hechas.get(clave);
    if (c === void 0) this.hechas.set(clave, c = JSON.stringify(arma()));
    return c;
  }
  arbol(bracket) {
    const b = this.sql.exec("select b.size, coalesce(c.rounds_to_win,2) rtw from brackets b left join categories c on c.id=b.category_id where b.id=?", bracket).one();
    const filas = this.sql.exec("select * from matches where bracket_id=? order by round_number, slot", bracket).toArray();
    const rs = this.sql.exec("select s.* from round_scores s join matches m on m.id=s.match_id where m.bracket_id=? order by s.round_number", bracket).toArray();
    const salida = (m) => m.status === "pending" || m.status === "no_contest" ? { kind: m.status } : m.status === "bye" ? { kind: "bye", winner: m.winner_id } : m.forfeited_athlete_id ? { kind: m.status === "finished" ? "abandoned" : "withdrawn", winner: m.winner_id, gone: m.forfeited_athlete_id, motive: m.win_method } : { kind: m.status === "finished" ? "fought" : "automatic", winner: m.winner_id };
    const matches = filas.map((m) => ({ round: m.round_number, slot: m.slot, red: m.athlete_red_id, blue: m.athlete_blue_id, outcome: salida(m), rounds: rs.filter((r) => r.match_id === m.id).map((r) => [r.red_points, r.blue_points]) }));
    return { filas, arbol: { size: b.size, roundsToWin: b.rtw, matches } };
  }
  accion(id, usuario, regla) {
    const ref = this.sql.exec("select bracket_id from matches where id=?", id).toArray()[0];
    if (!ref) return json({ detail: "Combate no encontrado" }, 404);
    if (this.torneo().status !== "in_progress") return json({ detail: "Solo se pueden cargar resultados con el torneo en curso" }, 409);
    const { filas, arbol } = this.arbol(ref.bracket_id), at = filas.findIndex((f) => f.id === id), antes = arbol.matches[at].rounds.length;
    const error = regla(arbol, at);
    if (error) {
      const orden = error.match(/expected: (\d+), sent: (-?\d+)/);
      const [s, d] = orden ? [409, `El round que sigue es el ${orden[1]}, no el ${orden[2]}; recarg\xE1 el combate`] : DETALLE[error];
      return json({ detail: d }, s);
    }
    const ahora = (/* @__PURE__ */ new Date()).toISOString().slice(0, 23) + "000", tocadas = [];
    const round = this.ctx.storage.transactionSync(() => {
      arbol.matches.forEach((m2, i) => {
        const f = filas[i], o = m2.outcome, estado = { fought: "finished", abandoned: "finished", withdrawn: "walkover", automatic: "walkover" }[o.kind] ?? o.kind;
        const gone = "gone" in o ? o.gone : null, gana = winnerOf(o);
        if (f.athlete_red_id === m2.red && f.athlete_blue_id === m2.blue && f.status === estado && f.winner_id === gana) return;
        const n = { ...f, athlete_red_id: m2.red, athlete_blue_id: m2.blue, status: estado, winner_id: gana, forfeited_athlete_id: gone };
        if (i === at) {
          n.finished_at = ahora;
          n.win_method = "motive" in o ? o.motive : "points";
          if (gone) n.result_recorded_by = usuario;
        }
        this.sql.exec("update matches set athlete_red_id=?,athlete_blue_id=?,status=?,winner_id=?,forfeited_athlete_id=?,finished_at=?,win_method=?,result_recorded_by=? where id=?", n.athlete_red_id, n.athlete_blue_id, n.status, n.winner_id, n.forfeited_athlete_id, n.finished_at, n.win_method, n.result_recorded_by, n.id);
        tocadas.push({ t: "matches", f: Object.fromEntries(MATCH_COLS.map((c) => [c, n[c]])) });
      });
      let r = null;
      const m = arbol.matches[at];
      if (m.rounds.length > antes) {
        const [red, blue] = m.rounds[antes], rid = this.sql.exec("update ajustes set v=v+1 where k='round_id' returning v").one().v;
        r = { round_number: antes + 1, red_points: red, blue_points: blue, id: rid, match_id: id, round_winner_id: red > blue ? m.red : m.blue };
        this.sql.exec("insert into round_scores values(?,?,?,?,?,?,?)", rid, id, r.round_number, red, blue, r.round_winner_id, usuario);
        tocadas.push({ t: "round_scores", f: { ...r, recorded_by: usuario } });
      }
      if (this.env.ESPEJO) this.sql.exec("insert into pendientes(fila) values(?)", JSON.stringify(tocadas));
      return r;
    });
    this.hechas.clear();
    if (this.pantallas.size) this.repartir();
    if (this.env.ESPEJO) this.ctx.waitUntil(this.espejar());
    return round ? json(round, 201) : json(this.leer(this.combates("m.id=?", id)[0]));
  }
  repartir() {
    const t = this.tablero(), areas = t.areas.map((a) => JSON.stringify(a));
    const trama = enc.encode(areas.filter((a, i) => a !== this.areas[i]).map((a) => `event: area
data: ${a}

`).join(""));
    this.areas = areas;
    if (trama.length) for (const w of this.pantallas) w.write(trama).catch(() => this.pantallas.delete(w));
  }
  pantalla() {
    const t = this.tablero();
    this.areas = t.areas.map((a) => JSON.stringify(a));
    const { readable, writable } = new TransformStream(void 0, { highWaterMark: 64 }), w = writable.getWriter();
    this.pantallas.add(w);
    w.closed.catch(() => this.pantallas.delete(w));
    w.write(enc.encode(`retry: 3000

event: snapshot
data: ${JSON.stringify(t)}

`)).catch(() => {
    });
    return new Response(readable, { headers: { "content-type": "text/event-stream", "cache-control": "no-cache" } });
  }
  async espejar() {
    if (this.espejando) return;
    this.espejando = true;
    try {
      for (; ; ) {
        const f = this.sql.exec("select n, fila from pendientes order by n limit 50").toArray();
        if (!f.length) return;
        const r = await fetch(this.env.ESPEJO, { method: "POST", body: `[${f.map((x) => x.fila).join(",")}]`, signal: AbortSignal.timeout(5e3) });
        if (!r.ok) throw new Error(String(r.status));
        this.sql.exec("delete from pendientes where n<=?", f.at(-1).n);
      }
    } catch {
      await this.ctx.storage.setAlarm(Date.now() + 2e3);
    } finally {
      this.espejando = false;
    }
  }
  async alarm() {
    this.sql.exec("insert or replace into ajustes values('alarma',?)", Date.now());
    if (this.env.ESPEJO) await this.espejar();
  }
  async usuario(req) {
    const [a, b, c] = (req.headers.get("authorization") ?? "").replace(/^Bearer /, "").split(".");
    const de = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (x) => x.charCodeAt(0));
    if (!c) return null;
    const k = await crypto.subtle.importKey("raw", enc.encode(this.env.CLAVE), { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
    if (!await crypto.subtle.verify("HMAC", k, de(c), enc.encode(`${a}.${b}`))) return null;
    const p = JSON.parse(new TextDecoder().decode(de(b)));
    if (p.exp + 30 < Date.now() / 1e3) return null;
    if (p.sub === "admin" && !p.team) return p.sub;
    const u = this.sql.exec("select roles from team where username=?", p.sub).toArray()[0];
    return u && /admin|control_table/.test(u.roles) ? p.sub : null;
  }
  async fetch(req) {
    const { pathname } = new URL(req.url), ok = (c) => new Response(c, { headers: { "content-type": "application/json" } });
    let x;
    if ((x = pathname.match(/\/matches\/(\d+)\/(rounds|forfeit)$/)) && req.method === "POST") {
      const u = await this.usuario(req);
      if (!u) return json({ detail: "No autenticado: falta el token de acceso" }, 401);
      const c = await req.json(), id = Number(x[1]);
      if (x[2] === "forfeit") return this.accion(id, u, (t, at) => forfeit(t, at, c.athlete_id, c.win_method ?? "withdrawal"));
      if (![c.round_number, c.red_points, c.blue_points].every(Number.isInteger)) return json({ detail: "campos" }, 422);
      return this.accion(id, u, (t, at) => recordRound(t, at, c.round_number, [c.red_points, c.blue_points]));
    }
    if (x = pathname.match(/\/categories\/(\d+)\/bracket$/)) return ok(this.foto(pathname, () => this.llave(Number(x[1]))));
    if (pathname.endsWith("/summary")) return ok(this.foto("resumen", () => this.resumen()));
    if (pathname.endsWith("/live/stream")) return this.pantalla();
    if (pathname.endsWith("/live")) return ok(this.foto("live", () => this.tablero()));
    if (pathname.endsWith("/_sembrar")) return json({ bytes: this.sembrar(await req.json()) });
    if (pathname.endsWith("/_rounds")) return json(this.sql.exec("select match_id,round_number,red_points,blue_points from round_scores").toArray());
    if (pathname.endsWith("/_estado")) return json({ pendientes: this.sql.exec("select count(*) n from pendientes").one().n, alarma: this.sql.exec("select v from ajustes where k='alarma'").toArray()[0]?.v ?? null, pantallas: this.pantallas.size });
    if (pathname.endsWith("/_alarma")) {
      await this.ctx.storage.setAlarm(Date.now() + 5e3);
      return json({ para: Date.now() + 5e3 });
    }
    if (pathname.endsWith("/_marca")) {
      try {
        return json(await this.ctx.storage.getCurrentBookmark());
      } catch (e) {
        return json(String(e));
      }
    }
    if (pathname.endsWith("/_matar")) this.ctx.abort("muerte de prueba");
    return json({ detail: "No encontrado" }, 404);
  }
};
var Indice = class extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    ctx.storage.sql.exec("create table if not exists i(k text primary key, t integer) without rowid");
  }
  guardar(filas) {
    for (const [k, t] of filas) this.ctx.storage.sql.exec("insert or replace into i values(?,?)", k, t);
  }
  donde(k) {
    return this.ctx.storage.sql.exec("select t from i where k=?", k).toArray()[0]?.t ?? null;
  }
};
var sabidos = /* @__PURE__ */ new Map();
var index_default = {
  async fetch(req, env) {
    const { pathname } = new URL(req.url);
    let t = Number(pathname.match(/\/tournaments\/(\d+)\//)?.[1]) || null;
    const k = pathname.match(/\/(matches|categories)\/(\d+)\//);
    if (!t && k) {
      const clave = k[1][0] + k[2];
      t = sabidos.get(clave) ?? null;
      if (!t && (t = await env.INDICE.getByName("todo").donde(clave))) sabidos.set(clave, t);
    }
    if (pathname === "/_indice") {
      await env.INDICE.getByName("todo").guardar(await req.json());
      return json("ok");
    }
    if (pathname === "/health") return json("ok");
    if (!t) return json({ detail: "No encontrado" }, 404);
    return env.TORNEOS.getByName("torneo-" + t, { locationHint: "enam" }).fetch(req);
  }
};
export {
  Indice,
  Torneo,
  index_default as default
};
