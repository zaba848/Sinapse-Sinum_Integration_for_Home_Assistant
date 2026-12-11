"""Constants in const.py are read somewhere, and hub state values are not repeated as literals.

A constant nothing reads only suggests support that comes from elsewhere (for example a sensor type the
integration handles by payload key). Tests count as readers: some constants exist for protocol tests.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "custom_components" / "sinum"
CONST = PACKAGE / "const.py"


def _constants() -> set[str]:
    names: set[str] = set()
    for node in ast.parse(CONST.read_text(encoding="utf-8")).body:
        targets = node.targets if isinstance(node, ast.Assign) else [getattr(node, "target", None)]
        names.update(t.id for t in targets if isinstance(t, ast.Name))
    return names


def _read_names(path: Path) -> set[str]:
    """Names a file reads: loads, attribute names and imported names (definitions do not count)."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.ImportFrom):
            found.update(alias.name for alias in node.names)
    return found


def test_every_constant_is_read_by_the_integration_or_a_test():
    readers = [*PACKAGE.glob("*.py"), *(ROOT / "tests").rglob("*.py")]
    used: set[str] = set().union(*(_read_names(path) for path in readers))

    assert sorted(_constants() - used) == []


def test_the_wicket_switch_compares_states_through_constants():
    source = (PACKAGE / "switch_virtual.py").read_text(encoding="utf-8")
    wicket = next(
        node
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ClassDef) and node.name == "SinumWicketSwitch"
    )
    literals = {
        node.value
        for node in ast.walk(wicket)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    names = {node.id for node in ast.walk(wicket) if isinstance(node, ast.Name)}

    assert literals & {"unlocked", "open"} == set()
    assert {"WICKET_STATE_UNLOCKED", "WICKET_STATE_OPEN"} <= names
