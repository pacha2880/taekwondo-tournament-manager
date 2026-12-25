"""Postgres -> SQLite: esquema STRICT sacado del catálogo y filas. python pasa.py <base> <salida.sql>"""
import sys, json, datetime, decimal, psycopg
base, out = sys.argv[1:3]
db = psycopg.connect(f"host=localhost port=5433 user=taekwondo password=taekwondo dbname={base}")
q = lambda s, *a: db.execute(s, a or None).fetchall()
enums = {t: l for t, l in q("select t.typname, array_agg(e.enumlabel::text order by e.enumsortorder) from pg_type t join pg_enum e on e.enumtypid=t.oid group by 1")}
tables = [t for t, in q("select relname from pg_class where relkind='r' and relnamespace='public'::regnamespace and relname<>'alembic_version' order by oid")]
fks = {}
for t, d, target in q("select conrelid::regclass::text, pg_get_constraintdef(oid), confrelid::regclass::text from pg_constraint where contype='f' and connamespace='public'::regnamespace"): fks.setdefault(t, []).append((d, target))
order, left = [], list(tables)
while left:
    ready = [t for t in left if all(r in order or r == t for _, r in fks.get(t, []))]
    if not ready: ready = left[:1]
    order += ready; left = [t for t in left if t not in ready]
def lit(v):
    if v is None: return "NULL"
    if isinstance(v, bool): return str(int(v))
    if isinstance(v, decimal.Decimal): return str(int((v * 10000).to_integral_exact()))
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, datetime.datetime): v = v.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    elif isinstance(v, datetime.date): v = v.isoformat()
    elif isinstance(v, (dict, list)): v = json.dumps(v, ensure_ascii=False)
    return "'" + str(v).replace("'", "''") + "'"
sql, counts = [], {}
for t in order:
    cols, names = [], []
    pk = q("select a.attname from pg_index i join pg_attribute a on a.attrelid=i.indrelid and a.attnum=any(i.indkey) where i.indrelid=%s::regclass and i.indisprimary", t)
    pk = [p for p, in pk]
    for name, udt, null, length, scale, default in q("select column_name, udt_name, is_nullable, character_maximum_length, numeric_scale, column_default from information_schema.columns where table_name=%s and table_schema='public' order by ordinal_position", t):
        names.append(name)
        if pk == [name]: cols.append(f"{name} INTEGER PRIMARY KEY AUTOINCREMENT"); continue
        kind, check = {"int4": ("INTEGER", None), "float8": ("REAL", None), "bool": ("INTEGER", f"{name} in (0,1)"), "numeric": ("INTEGER", None), "timestamp": ("TEXT", f"{name} glob '????-??-??T??:??:??.??????Z'"), "date": ("TEXT", f"date({name}) is {name}"), "json": ("TEXT", f"json_valid({name})")}.get(udt, ("TEXT", None))
        if length: check = f"length({name})<={length}"
        if udt in enums: check = f"{name} in ({','.join(lit(e) for e in enums[udt])})"
        d = ""
        if default and "nextval" not in default:
            v = default.split("::")[0]; d = f" DEFAULT {dict(true='1', false='0').get(v, v)}"
        cols.append(f"{name} {kind}{'' if null == 'YES' else ' NOT NULL'}{d}{f' CHECK ({check})' if check else ''}")
    if len(pk) > 1: cols.append(f"PRIMARY KEY ({','.join(pk)})")
    cols += [d.replace("public.", "") for d, in q("select pg_get_constraintdef(oid) from pg_constraint where contype='u' and conrelid=%s::regclass", t)]
    cols += [d + " DEFERRABLE INITIALLY DEFERRED" for d, _ in fks.get(t, [])]
    sql.append(f"CREATE TABLE {t} ({', '.join(cols)}) STRICT")
    rows = db.execute(f'select {",".join(names)} from {t} order by 1').fetchall(); counts[t] = len(rows)
    for i in range(0, len(rows), 50): sql.append(f"INSERT INTO {t} ({','.join(names)}) VALUES " + ",".join("(" + ",".join(map(lit, r)) + ")" for r in rows[i:i+50]))
sql += [d.replace("public.", "").replace("USING btree ", "") for d, in q("select indexdef from pg_indexes where schemaname='public' and indexname like 'ix_%'")]
sql += ["CREATE INDEX ix_categories_tournament ON categories(tournament_id)", "CREATE INDEX ix_registrations_category ON registrations(category_id)", "CREATE INDEX ix_brackets_tournament ON brackets(tournament_id)", "CREATE TABLE version_torneo (tournament_id INTEGER PRIMARY KEY, version INTEGER NOT NULL) STRICT", "INSERT INTO version_torneo SELECT id, 1 FROM tournaments", "CREATE TABLE guardia (ok INTEGER NOT NULL) STRICT"]
open(out, "w").write(";\n".join(sql) + ";\n"); json.dump(sql, open(out.replace(".sql", ".json"), "w"), ensure_ascii=False)
json.dump(counts, open(out.replace(".sql", ".cuentas.json"), "w")); print(len(sql), "sentencias", sum(counts.values()), "filas", sum(map(len, sql)) // 1024, "KB")
