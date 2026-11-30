"""The speech core stays independent of the application (D-016)."""

from __future__ import annotations

import ast
from pathlib import Path

import alaud.speech

CORE = "alaud.speech"


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module)
    return modules


def test_core_imports_only_itself_from_cvl() -> None:
    package = Path(alaud.speech.__file__).parent
    for path in sorted(package.glob("*.py")):
        outside = {
            m
            for m in imported_modules(path)
            if m.split(".")[0] == "alaud" and m != CORE and not m.startswith(CORE + ".")
        }
        assert not outside, f"{path.name} imports {sorted(outside)}"
