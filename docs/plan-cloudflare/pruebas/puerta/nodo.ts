import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { serve } from "@hono/node-server";
registerHooks({ load: (url, context, next) => url.endsWith(".sql") ? { format: "module", shortCircuit: true, source: `export default ${JSON.stringify(readFileSync(new URL(url), "utf8"))}` } : next(url, context) });
const { default: door } = await import("./puerta");
const env = { DB: { connectionString: process.env.DB_URL }, SECRET_KEY: process.env.SECRET_KEY, ORIGIN: process.env.ORIGIN };
serve({ port: Number(process.env.PORT), fetch: (request) => door.fetch(request, env, { waitUntil() {}, passThroughOnException() {} }) });
