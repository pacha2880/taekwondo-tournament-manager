import sys
import sqlalchemy as sa
import app.models
from app.database import Base
from esquema import statements

TABLES = Base.metadata.sorted_tables
SEQUENCED = [t for t in TABLES if len(t.primary_key) == 1]


NEXT_MATCH = app.models.Match.__table__.c.next_match_id


def copy_rows(source: sa.Connection, target: sa.Connection) -> int:
    total = 0
    for table in TABLES:
        rows = [dict(row) for row in source.execute(sa.select(table).order_by(*table.primary_key)).mappings()]
        for row in rows:
            for column in table.columns:
                if isinstance(column.type, sa.JSON) and row[column.name] is None:
                    row[column.name] = sa.null()
        if rows:
            target.execute(sa.insert(table), [row | {"next_match_id": None} for row in rows] if table is NEXT_MATCH.table else rows)
        if table is NEXT_MATCH.table and rows:
            target.execute(sa.update(table).where(table.c.id == sa.bindparam("row")).values(next_match_id=sa.bindparam("next")), [{"row": row["id"], "next": row["next_match_id"]} for row in rows])
        total += len(rows)
    return total


def to_sqlite(postgres: sa.Engine, path: str) -> int:
    lite = sa.create_engine(f"sqlite:///{path}")
    with postgres.connect() as source, lite.begin() as target:
        for statement in statements():
            target.exec_driver_sql(statement)
        total = copy_rows(source, target)
        assert not target.exec_driver_sql("pragma foreign_key_check").all()
        target.exec_driver_sql("delete from sqlite_sequence")
        for table in SEQUENCED:
            last, called = source.exec_driver_sql(f"select last_value, is_called from {table.name}_id_seq").one()
            target.exec_driver_sql("insert into sqlite_sequence (name, seq) values (?, ?)", (table.name, last if called else last - 1))
    lite.dispose()
    return total


def to_postgres(path: str, postgres: sa.Engine) -> int:
    lite = sa.create_engine(f"sqlite:///{path}")
    with lite.connect() as source, postgres.begin() as target:
        target.exec_driver_sql("truncate " + ", ".join(t.name for t in TABLES) + " restart identity cascade")
        total = copy_rows(source, target)
        for name, last in source.exec_driver_sql("select name, seq from sqlite_sequence").all():
            target.exec_driver_sql(f"select setval('{name}_id_seq', {max(last, 1)}, {'true' if last else 'false'})")
    lite.dispose()
    return total


def writable_though_closed(url: str) -> sa.Engine:
    return sa.create_engine(url, connect_args={"options": "-c default_transaction_read_only=off"})


def dump(postgres: sa.Engine) -> dict[str, list]:
    with postgres.connect() as connection:
        found = {t.name: connection.exec_driver_sql(f"select {t.name}::text from {t.name} order by 1").scalars().all() for t in TABLES}
        found["secuencias"] = [tuple(connection.exec_driver_sql(f"select '{t.name}', last_value, is_called from {t.name}_id_seq").one()) for t in SEQUENCED]
        return found


if __name__ == "__main__":
    way, url, path = sys.argv[1:]
    engine = sa.create_engine(url) if way == "ida" else writable_though_closed(url)
    print((to_sqlite(engine, path) if way == "ida" else to_postgres(path, engine)), "filas")
