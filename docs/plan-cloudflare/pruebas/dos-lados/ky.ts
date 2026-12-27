import { DummyDriver, Kysely, SqliteAdapter, SqliteIntrospector, SqliteQueryCompiler, sql, type Compilable, type Generated } from "kysely";
import { openFile } from "./nodo";
type Database = { clubs: { id: Generated<number>; name: string } };
const db = new Kysely<Database>({ dialect: { createAdapter: () => new SqliteAdapter(), createDriver: () => new DummyDriver(), createIntrospector: (d) => new SqliteIntrospector(d), createQueryCompiler: () => new SqliteQueryCompiler() } });
const all = <Row>(storage: DurableObjectStorage, query: Compilable<Row>): Row[] => { const { sql, parameters } = query.compile(); return storage.sql.exec(sql, ...parameters as SqlStorageValue[]).toArray() as Row[]; };
const storage = openFile(process.argv[2]);
const ids = JSON.stringify([1, 2, 3]);
console.log(all(storage, db.selectFrom("clubs").select(["id", "name"]).where("id", "in", sql<number>`(select value from json_each(${ids}))`)));
