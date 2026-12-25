// agrupador por transacción, para imitar a Hyperdrive: node pileta.mjs <puerto> <puerto de la base> <base>
import net from "node:net";
const [port, up, database] = process.argv.slice(2), idle = [], waiting = []; let opened = 0; const MAX = 10;
const msg = (t, b) => { const h = Buffer.alloc(5); h.write(t); h.writeInt32BE(b.length + 4, 1); return Buffer.concat([h, b]); };
const ready = msg("Z", Buffer.from("I"));
function frames(onFrame) { let rest = Buffer.alloc(0); return (d) => { rest = Buffer.concat([rest, d]); while (rest.length >= 5) { const n = 1 + rest.readInt32BE(1); if (rest.length < n) break; onFrame(rest.subarray(0, n)); rest = rest.subarray(n); } }; }
function open() {
  opened++; const s = net.connect(+up, "127.0.0.1"), link = { s, client: null, done: null }; s.setNoDelay(true);
  const body = Buffer.from(`user\0taekwondo\0database\0${database}\0client_encoding\0UTF8\0\0`), head = Buffer.alloc(8); head.writeInt32BE(body.length + 8); head.writeInt32BE(196608, 4);
  s.write(Buffer.concat([head, body])); let up_ = false, out = [];
  s.on("data", frames((f) => { const z = f[0] === 90;
    if (!up_) { if (f[0] === 82 && f.readInt32BE(5) !== 0) { if (f.readInt32BE(5) === 3) s.write(msg("p", Buffer.from("taekwondo\0"))); else { console.error("auth", f.readInt32BE(5)); process.exit(1); } } if (z) { up_ = true; free(link); } return; }
    out.push(f); if (z) { const c = link.client; c?.write(Buffer.concat(out)); out = []; if (f[5] === 73) { link.done?.(); free(link); } } }));
  s.on("error", () => {}); s.on("close", () => { opened--; });
}
function free(link) { link.client = null; const w = waiting.shift(); if (w) w(link); else idle.push(link); }
const take = () => new Promise((r) => { const l = idle.pop(); if (l) return r(l); waiting.push(r); if (opened < MAX) open(); });
net.createServer((c) => { c.setNoDelay(true); let started = false, link = null, queue = Promise.resolve(), pre = Buffer.alloc(0);
  const feed = frames((f) => { if (f[0] === 88) return; const copy = Buffer.from(f); queue = queue.then(async () => { if (!link) { link = await take(); link.client = c; link.done = () => { link = null; }; } link.s.write(copy); }); });
  c.on("data", (d) => { if (started) return feed(d); pre = Buffer.concat([pre, d]); while (pre.length >= 8) { const n = pre.readInt32BE(0), code = pre.readInt32BE(4); if (pre.length < n) return; pre = pre.subarray(n); if (code === 80877103) { c.write("N"); continue; }
      started = true; c.write(Buffer.concat([msg("R", Buffer.from([0, 0, 0, 0])), msg("S", Buffer.from("client_encoding\x00UTF8\x00")), msg("S", Buffer.from("server_version\x0016.0\0")), msg("K", Buffer.alloc(8)), ready])); if (pre.length) feed(pre); return; } });
  c.on("error", () => {}); c.on("close", () => { if (link) { link.s.destroy(); link = null; } });
}).listen(+port, "127.0.0.1", () => console.log("pileta", port));
