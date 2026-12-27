import sys
import sqlalchemy as sa
from sqlalchemy.schema import CreateIndex
import app.models
from app.database import Base

KINDS = [(sa.Boolean, "INTEGER", "{0} in (0, 1)"), (sa.JSON, "TEXT", "json_valid({0})"), (sa.DateTime, "TEXT", "{0} glob '????-??-?? ??:??:??.??????'"),
         (sa.Date, "TEXT", "date({0}) is {0}"), (sa.Integer, "INTEGER", None), (sa.Numeric, "REAL", None)]


def literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def column(c: sa.Column) -> str:
    if c.primary_key and len(c.table.primary_key) == 1:
        return f"{c.name} INTEGER PRIMARY KEY AUTOINCREMENT"
    if isinstance(c.type, sa.Enum):
        kind, check = "TEXT", f"{c.name} in ({', '.join(map(literal, c.type.enums))})"
    elif isinstance(c.type, sa.String):
        kind, check = "TEXT", f"length({c.name}) <= {c.type.length}" if c.type.length else None
    else:
        kind, check = next((k, r and r.format(c.name)) for t, k, r in KINDS if isinstance(c.type, t))
    default = "" if c.server_default is None else c.server_default.arg
    default = {"true": "1", "false": "0"}.get(str(default), default if str(default).isdigit() else literal(str(default)) if default != "" else "")
    return " ".join(p for p in [c.name, kind, "" if c.nullable else "NOT NULL", f"DEFAULT {default}" if default != "" else "", f"CHECK ({check})" if check else ""] if p)


def statements() -> list[str]:
    found = []
    for table in Base.metadata.sorted_tables:
        lines = [column(c) for c in table.columns]
        if len(table.primary_key) > 1:
            lines.append(f"PRIMARY KEY ({', '.join(c.name for c in table.primary_key)})")
        lines += [f"UNIQUE ({c.name})" for c in table.columns if c.unique and not c.index]
        lines += [f"UNIQUE ({', '.join(c.name for c in u.columns)})" for u in table.constraints if isinstance(u, sa.UniqueConstraint) and len(u.columns) > 1]
        lines += [f"FOREIGN KEY ({f.parent.name}) REFERENCES {f.column.table.name} ({f.column.name})" for f in sorted(table.foreign_keys, key=lambda f: f.parent.name)]
        found.append(f"CREATE TABLE {table.name} (\n  " + ",\n  ".join(lines) + "\n) STRICT")
        found += [str(CreateIndex(i).compile(dialect=sa.dialects.sqlite.dialect())).strip() for i in sorted(table.indexes, key=lambda i: i.name)]
    return found


if __name__ == "__main__":
    print(";\n\n".join(statements()) + ";")
