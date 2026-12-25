import http from "node:http";
const [,, base, tipo, tasa, segundos, torneo] = process.argv;
const agent = new http.Agent({ keepAlive: true, maxSockets: 2000 });
const get = (p) => new Promise((ok, mal) => {
  const r = http.get(base + p, { agent, timeout: 10000 }, (res) => { const t = []; res.on("data", (d) => t.push(d)); res.on("end", () => res.statusCode === 200 ? ok(Buffer.concat(t)) : mal(new Error("http " + res.statusCode))); });
  r.on("timeout", () => r.destroy(new Error("tiempo"))); r.on("error", mal);
});
const T = `/api/v1/tournaments/${torneo}`, C = `/api/v1/categories?tournament_id=${torneo}&has_registrants=true`;
const cats = JSON.parse(await get(C)).filter((c) => c.has_bracket).map((c) => c.id);
const paginas = {
  hoy: async () => { await get(T); const cs = JSON.parse(await get(C)); await Promise.all(cs.filter((c) => c.has_bracket).map((c) => get(`/api/v1/categories/${c.id}/bracket`))); await get(T + "/exhibition-brackets"); },
  avance: async () => { await get(T); await Promise.all([get(C), get(T + "/progress"), get(T + "/exhibition-brackets")]); },
  llave: async () => { const c = cats[Math.floor(Math.random() * cats.length)]; await Promise.all(["", "/bracket", "/registrants"].map((x) => get(`/api/v1/categories/${c}${x}`))); await get(T); await get(T + "/podiums"); },
  mezcla: () => Math.random() < 0.3 ? paginas.avance() : paginas.llave(),
};
await paginas[tipo](); console.log("lista");
const t = [], fallas = {}; let n = 0, vivas = 0; const fin = Date.now() + segundos * 1000, t0 = performance.now();
while (Date.now() < fin) {
  while (n < (performance.now() - t0) / 1000 * tasa) { n++; vivas++; const a = performance.now(); paginas[tipo]().then(() => t.push(performance.now() - a), (e) => { fallas[e.message] = (fallas[e.message] || 0) + 1; }).finally(() => vivas--); }
  await new Promise((r) => setTimeout(r, 2));
}
const sin = vivas; t.sort((a, b) => a - b); const q = (x) => t.length ? Math.round(t[Math.min(t.length - 1, Math.floor(t.length * x))]) : null;
console.log(JSON.stringify({ pedidas: n, servidas: t.length, sin_terminar: sin, fallas, p50: q(.5), p95: q(.95) })); process.exit(0);
