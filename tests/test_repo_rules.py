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
SERVICES_THAT_COMMIT_IN_THEIR_OWN_BACKGROUND_SESSION = {"closing_emails.py", "outbox.py"}


def _comments(path: Path) -> list[str]:
    tokens = tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline)
    return [token.string for token in tokens if token.type == tokenize.COMMENT and not token.string.startswith("# noqa")]


def _docstrings(path: Path) -> list[str]:
    documented = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    nodes = [node for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))) if isinstance(node, documented)]
    return [docstring for node in nodes if (docstring := ast.get_docstring(node))]


def _imported_modules(path: Path) -> set[str]:
    imported = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom):
            imported.update({node.module or "", *(f"{node.module}.{alias.name}" for alias in node.names)})
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
    return imported


def _imports_from(path: Path, package: str) -> bool:
    return any(module == package or module.startswith(f"{package}.") for module in _imported_modules(path))


def _methods_called(tree: ast.AST) -> set[str]:
    return {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}


def test_the_code_has_no_comments_or_docstrings():
    found = {str(path.relative_to(ROOT)): notes for path in SOURCES if (notes := _comments(path) + _docstrings(path))}

    assert found == {}


def test_the_simulator_does_not_import_the_code_it_judges():
    judges = [path for path in (ROOT / "tests" / "simulation").glob("*.py") if not path.name.startswith("test_")]
    importers = {path.name for path in judges if _imports_from(path, "app")}

    assert importers == SIMULATION_HELPERS_THAT_READ_APP_CONSTANTS


def test_routers_only_translate_http():
    routers = list((ROOT / "app" / "api").glob("*.py"))

    assert [path.name for path in routers if _imports_from(path, "app.api")] == []
    assert [path.name for path in routers if _imported_modules(path) & {"sqlalchemy", "sqlalchemy.select"}] == []


def test_services_know_nothing_of_the_routers_and_leave_the_commit_to_them():
    services = list((ROOT / "app" / "services").glob("*.py"))
    committers = {path.name for path in services if "commit" in _methods_called(ast.parse(path.read_text(encoding="utf-8")))}

    assert [path.name for path in services if _imports_from(path, "app.api") or _imports_from(path, "app.auth")] == []
    assert committers == SERVICES_THAT_COMMIT_IN_THEIR_OWN_BACKGROUND_SESSION


def test_log_messages_are_fixed_templates_because_alerts_publish_them_and_there_are_minors():
    written_with_data = [
        f"{path.relative_to(ROOT)}:{node.lineno}"
        for path in (ROOT / "app").rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "logger"
        and not (node.args and isinstance(node.args[0], ast.Constant))
    ]

    assert written_with_data == []


def test_migrations_only_add():
    destructive = set()
    for path in (ROOT / "alembic" / "versions").glob("*.py"):
        functions = [node for node in ast.parse(path.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef)]
        upgrade = next(function for function in functions if function.name == "upgrade")
        if _methods_called(upgrade) & DESTRUCTIVE_OPERATIONS:
            destructive.add(path.name)

    assert destructive == ACCEPTED_DESTRUCTIVE_MIGRATIONS


def test_the_suite_refuses_to_wipe_the_development_database(monkeypatch):
    development = "postgresql+psycopg://taekwondo:taekwondo@localhost:5432/taekwondo"
    monkeypatch.setenv("DATABASE_URL", development)

    with pytest.raises(pytest.exit.Exception, match="«taekwondo»"):
        refuse_to_wipe_a_database_that_is_not_for_tests(development)
    refuse_to_wipe_a_database_that_is_not_for_tests(development + "_test")
