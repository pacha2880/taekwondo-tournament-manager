import argparse
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.database import Base, normalize_database_url  # noqa: E402
import app.models  # noqa: E402,F401
from seed_demo_api import API_URLS, env_setting, seed  # noqa: E402


def refuse_dev_url_that_would_empty_prod(dev_url: URL) -> None:
    prod_url = make_url(normalize_database_url(env_setting("prod", "DATABASE_URL")))
    if dev_url.host == prod_url.host:
        sys.exit("DEV_DATABASE_URL apunta al mismo servidor que PROD_DATABASE_URL: no se borró nada.")


def database_url(env: str) -> URL:
    if env == "local":
        raw = os.environ.get("DATABASE_URL", "sqlite:///./dev.db")
    else:
        raw = env_setting(env, "DATABASE_URL")
    url = make_url(normalize_database_url(raw))
    if env == "dev":
        refuse_dev_url_that_would_empty_prod(url)
    return url


def describe(url: URL) -> str:
    return url.database if url.drivername.startswith("sqlite") else f"{url.host} / {url.database}"


def delete_app_data_keeping_alembic_version(url: URL) -> None:
    app_tables_children_first = [table.name for table in reversed(Base.metadata.sorted_tables)]
    with create_engine(url).begin() as connection:
        if url.drivername.startswith("sqlite"):
            for table in app_tables_children_first:
                connection.execute(text(f"DELETE FROM {table}"))
        else:
            connection.execute(text(f"TRUNCATE {', '.join(app_tables_children_first)} RESTART IDENTITY"))
    print(f"Borrado todo en {describe(url)}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Borra todos los datos de una base.")
    parser.add_argument("env", choices=API_URLS)
    parser.add_argument("--seed", action="store_true", help="después de borrar, carga los datos de prueba")
    parser.add_argument("--yes", action="store_true", help="no pedir confirmación")
    args = parser.parse_args()

    url = database_url(args.env)
    prompt = f"Se borran TODOS los datos de {args.env} ({describe(url)}). Escribí {args.env} para confirmar: "
    if not args.yes and input(prompt) != args.env:
        sys.exit("Cancelado. No se borró nada.")
    delete_app_data_keeping_alembic_version(url)
    if args.seed:
        seed(args.env)


if __name__ == "__main__":
    main()
