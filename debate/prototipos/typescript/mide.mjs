// arranca el Worker en miniflare sin el intermediario de wrangler dev: node mide.mjs <puerto> <puerto base>
import { Miniflare } from "/home/claude/work/wpy/node_modules/miniflare/dist/src/index.js";
import fs from "node:fs";
const [port, db] = process.argv.slice(2);
const files = fs.readdirSync("dist").filter((f) => f !== "index.js" && !f.endsWith(".map") && f !== "README.md");
const mf = new Miniflare({ port: +port, host: "127.0.0.1", workers: [{ name: "torneos", compatibilityDate: "2026-12-16", compatibilityFlags: ["nodejs_compat"], modulesRoot: "/tmp/t-4/dist",
  modules: [{ type: "ESModule", path: "/tmp/t-4/dist/index.js" }, ...files.map((f) => ({ type: "Text", path: "/tmp/t-4/dist/" + f }))],
  bindings: { SECRET_KEY: "medida-local-solo-para-la-prueba-0123456789" }, hyperdrives: { DB: `postgresql://taekwondo:taekwondo@127.0.0.1:${db}/tkd_t2?sslmode=disable` } }] });
await mf.ready; console.log("listo");
