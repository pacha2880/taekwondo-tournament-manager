import { createHash } from "node:crypto";
import { openFile } from "./nodo";
import { playEverything, rows } from "./partida";
const storage = openFile(process.argv[2]);
const start = performance.now(), { turns, seen } = playEverything(storage, 5);
console.log(turns, "rounds", ((performance.now() - start) / turns).toFixed(2), "ms cada uno", createHash("sha256").update(JSON.stringify([seen, rows(storage)])).digest("hex"));
