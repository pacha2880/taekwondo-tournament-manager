import { DatabaseSync, type SQLInputValue } from "node:sqlite";

export function openFile(path: string) {
  const db = new DatabaseSync(path);
  db.exec("pragma journal_mode = wal; pragma foreign_keys = on");
  const exec = (query: string, ...bindings: SQLInputValue[]) => {
    const found = db.prepare(query).all(...bindings).map((row) => ({ ...row }));
    return { toArray: () => found, one: () => found[0] };
  };
  const transactionSync = <T>(work: () => T): T => {
    db.exec("begin immediate");
    try { const result = work(); db.exec("commit"); return result; } catch (error) { db.exec("rollback"); throw error; }
  };
  return { sql: { exec }, transactionSync } as unknown as DurableObjectStorage;
}
