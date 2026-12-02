"""Layering: routes -> services -> repositories. Only repositories (and db/models/seed wiring) touch the database."""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "fairtoy"
DB_MODULES = ("sqlalchemy", "fairtoy.models", "fairtoy.db")


def imports(path: Path) -> set[str]:
    """Absolute module names imported by a file (relative imports resolved against the fairtoy package)."""
    package = ".".join(("fairtoy", *path.relative_to(SRC).parent.parts)).rstrip(".")
    out = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = package.split(".")[: len(package.split(".")) - node.level + 1] if node.level else []
            mod = ".".join([*base, node.module] if node.module else base)
            out.add(mod)
            out |= {f"{mod}.{a.name}" for a in node.names}
    return out


@pytest.mark.parametrize("path", [SRC / "services.py", *sorted((SRC / "domain").glob("*.py"))], ids=lambda p: p.name)
def test_business_logic_has_no_database_code(path):
    leaks = sorted(i for i in imports(path) if i.startswith(DB_MODULES))
    assert leaks == [], f"{path.name} imports database code: {leaks}"


def test_routes_only_talk_to_the_service():
    leaks = sorted(i for i in imports(SRC / "api" / "routes.py") if i.startswith((*DB_MODULES, "fairtoy.repositories")))
    assert leaks == [], leaks


def test_domain_does_not_depend_on_outer_layers():
    for path in (SRC / "domain").glob("*.py"):
        outer = sorted(i for i in imports(path) if i.startswith(("fairtoy.api", "fairtoy.services", "fairtoy.repositories")))
        assert outer == [], f"{path.name} imports {outer}"
