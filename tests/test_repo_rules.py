import ast
import io
import tokenize
from pathlib import Path

import pytest

from tests.conftest import refuse_to_wipe_a_database_that_is_not_for_tests

ROOT = Path(__file__).resolve().parent.parent
SOURCES = sorted(path for folder in ("app", "tests", "alembic", "scripts") for path in (ROOT / folder).rglob("*.py"))
DESTRUCTIVE_OPERATIONS = {"drop_table", "drop_column", "rename_table"}
ACCEPTED_DESTRUCTIVE_MIGRATIONS = {"e5c7a3f90b18_drop_legacy_columns.py"}
SIMULATION_HELPERS_THAT_READ_APP_CONSTANTS = {"generator.py"}


def _comments(path: Path) -> list[str]:
    tokens = tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline)
    return [token.string for token in tokens if token.type == tokenize.COMMENT and not token.string.startswith("# noqa")]


def _docstrings(path: Path) -> list[str]:
    documented = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    nodes = [node for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, documented)]
    return [docstring for node in nodes if (docstring := ast.get_docstring(node))]


def _imports_app(path: Path) -> bool:
    imported = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
    return any(module.split(".")[0] == "app" for module in imported)


def test_the_code_has_no_comments_or_docstrings():
    found = {str(path.relative_to(ROOT)): notes for path in SOURCES if (notes := _comments(path) + _docstrings(path))}

    assert found == {}


def test_the_simulator_does_not_import_the_code_it_judges():
    judges = [path for path in (ROOT / "tests" / "simulation").glob("*.py") if not path.name.startswith("test_")]
    importers = {path.name for path in judges if _imports_app(path)}

    assert importers == SIMULATION_HELPERS_THAT_READ_APP_CONSTANTS


def test_migrations_only_add():
    destructive = set()
    for path in (ROOT / "alembic" / "versions").glob("*.py"):
        functions = [node for node in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef)]
        upgrade = next(function for function in functions if function.name == "upgrade")
        called = {node.func.attr for node in ast.walk(upgrade) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
        if called & DESTRUCTIVE_OPERATIONS:
            destructive.add(path.name)

    assert destructive == ACCEPTED_DESTRUCTIVE_MIGRATIONS


def test_the_suite_refuses_to_wipe_the_development_database(monkeypatch):
    development = "postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo"
    monkeypatch.setenv("DATABASE_URL", development)

    with pytest.raises(pytest.exit.Exception, match="«taekwondo»"):
        refuse_to_wipe_a_database_that_is_not_for_tests(development)
    refuse_to_wipe_a_database_that_is_not_for_tests(development + "_test")
