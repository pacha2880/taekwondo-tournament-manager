import fs from "node:fs"; import zlib from "node:zlib";
const bytes = fs.readFileSync("/tmp/b-2/target/wasm32-unknown-unknown/release/repeticion.wasm");
const { instance } = await WebAssembly.instantiate(bytes); const x = instance.exports; const enc = new TextEncoder(), dec = new TextDecoder();
const replay = (t) => { const b = enc.encode(t), p = x.reserve(b.length); new Uint8Array(x.memory.buffer, p, b.length).set(b); const q = x.replay_at(p, b.length); const m = new Uint8Array(x.memory.buffer); let e = q; while (m[e]) e++; return dec.decode(m.subarray(q, e)); };
for (const f of process.argv.slice(2)) { let bad = 0, n = 0; const t = performance.now();
  for (const l of fs.readFileSync(f, "utf8").trim().split("\n")) { const [c, w] = l.split("\t"); n++; if (replay(c) !== w) bad++; }
  console.log(f, n, "torneos", bad, "distintos", ((performance.now() - t) / n).toFixed(3), "ms por torneo"); }
console.log("wasm", bytes.length, "gzip", zlib.gzipSync(bytes).length);
