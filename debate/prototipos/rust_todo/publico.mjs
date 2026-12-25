import http from "node:http";
const [,, base, tipo, tasa, segundos, torneo] = process.argv;
const agent = new http.Agent({ keepAlive: true, maxSockets: 2000 });
const get = (p, h = {}) => new Promise((ok, mal) => {
  const r = http.get(base + p, { agent, headers: h, timeout: 10000 }, (res) => { const t = []; res.on("data", (d) => t.push(d)); res.on("end", () => ok({ s: res.statusCode, h: res.headers, b: Buffer.concat(t) })); });
  r.on("timeout", () => r.destroy(new Error("tiempo"))); r.on("error", mal);
});
const bien = (r) => { if (r.s !== 200 && r.s !== 304) throw new Error("http " + r.s); return r; };
const T = `/api/v1/tournaments/${torneo}`, C = `/api/v1/categories?tournament_id=${torneo}&has_registrants=true`;
let etag;
const paginas = {
  foto: () => get(T + "/publication/summary").then(bien),
  etag: async () => { const r = bien(await get(T + "/publication/summary", etag ? { "if-none-match": etag } : {})); etag = r.h.etag; },
  resumen: async () => { bien(await get(T)); bien(await get(C)); bien(await get(`/sql/tournaments/${torneo}/summary`)); },
  solo_resumen: () => get(`/sql/tournaments/${torneo}/summary`).then(bien),
  kike: async () => { bien(await get(T)); const cs = JSON.parse(bien(await get(C)).b); await Promise.all(cs.filter((c) => c.has_bracket).map((c) => get(`/api/v1/categories/${c.id}/bracket`).then(bien))); },
  rust: async () => { const cs = JSON.parse(bien(await get(`/sql/categories?tournament_id=${torneo}&has_registrants=true`)).b); await Promise.all(cs.filter((c) => c.has_bracket).map((c) => get(`/sql/categories/${c.id}/bracket`).then(bien))); },
  pagina: () => get(`/pagina/${torneo}`).then(bien),
};
await paginas[tipo]();
console.log("lista");
const t = [], fallas = {}; let n = 0, vivas = 0;
const fin = Date.now() + segundos * 1000, t0 = performance.now();
while (Date.now() < fin) {
  while (n < (performance.now() - t0) / 1000 * tasa) { n++; vivas++; const a = performance.now(); paginas[tipo]().then(() => t.push(performance.now() - a), (e) => { fallas[e.message] = (fallas[e.message] || 0) + 1; }).finally(() => vivas--); }
  await new Promise((r) => setTimeout(r, 2));
}
const sin = vivas; t.sort((a, b) => a - b);
const q = (x) => t.length ? Math.round(t[Math.min(t.length - 1, Math.floor(t.length * x))]) : null;
console.log(JSON.stringify({ pedidas: n, servidas: t.length, sin_terminar: sin, fallas, p50: q(.5), p95: q(.95) }));
process.exit(0);
