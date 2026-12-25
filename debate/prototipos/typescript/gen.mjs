import { build } from "/home/claude/work/wpy/node_modules/esbuild/lib/main.js";
await build({ entryPoints: ["src/index.ts"], bundle: true, format: "esm", platform: "node", outfile: "gen/app.mjs", loader: { ".sql": "text" }, banner: { js: "import{createRequire}from'module';const require=createRequire(import.meta.url);" } });
const app = (await import("./gen/app.mjs")).default;
const r = await app.request("/openapi.json"); (await import("node:fs")).writeFileSync("gen/ts.json", JSON.stringify(await r.json(), null, 1));
