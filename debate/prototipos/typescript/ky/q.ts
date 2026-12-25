import type { Kysely } from "kysely"; import type { DB } from "./db";
export const good = (db: Kysely<DB>) => db.insertInto("round_scores").values({ match_id: 1, round_number: 1, red_points: 1, blue_points: 2 }).returning("id").execute();
export const lock = (db: Kysely<DB>) => db.selectFrom("tournaments").select("status").where("id", "=", 1).forUpdate().executeTakeFirst();
export const bad1 = (db: Kysely<DB>) => db.insertInto("round_scores").values({ match_id: 1, round_number: 1, red_points: 1, blue_points: 2 }).returning("idd").execute();
export const bad2 = (db: Kysely<DB>) => db.updateTable("matches").set({ status: "FINISHD" }).where("id", "=", 1).execute();
export const bad3 = (db: Kysely<DB>) => db.insertInto("round_scores").values({ match_id: 1, round_number: 1, red_points: 1 }).execute();
