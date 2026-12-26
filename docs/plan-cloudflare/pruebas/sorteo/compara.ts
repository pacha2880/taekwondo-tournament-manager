import { readFileSync } from "node:fs";
import { drawFirstRound } from "./sorteo.ts";
let different = 0, total = 0;
for (const line of readFileSync("casos.jsonl", "utf8").trim().split("\n")) {
  const { participants, tape, slots } = JSON.parse(line);
  let at = 0;
  const next = (kind: string, limit?: number) => {
    const [taped, value, tapedLimit] = tape[at++] ?? [];
    if (taped !== kind || tapedLimit !== limit) throw new Error(`cinta: ${kind} ${limit} contra ${taped} ${tapedLimit}`);
    return value;
  };
  total++;
  try {
    const mine = drawFirstRound(participants, { below: (limit) => next("below", limit), unit: () => next("unit") });
    if (JSON.stringify(mine) !== JSON.stringify(slots) || at !== tape.length) different++;
  } catch (error) { different++; if (different < 4) console.log(String(error)); }
}
console.log(`${total} sorteos, ${different} distintos`);
