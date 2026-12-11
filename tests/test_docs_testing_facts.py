"""Facts about the test suite that the README and the development guides state.

The README said the shared fixtures cover "All 8 buses" while the integration has 9 buses and the
fixture file holds devices of 6; a contributor could assume the registry snapshot covers custom device
module, OCPP and video devices. The development guides counted 20 skipped live end-to-end tests and,
two lines below, said `tests/hardware_in_loop/` holds no pytest modules, while those 20 tests are one.
"""

from __future__ import annotations

import json
from pathlib import Path

from custom_components.sinum._bus_registry import BUS_REGISTRY

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "sinum_devices.json"


def _buses_in_fixtures() -> int:
    fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
    return sum(
        any(
            key.startswith(f"{spec.name}_") and isinstance(value, dict) and "id" in value
            for key, value in fixtures.items()
        )
        for spec in BUS_REGISTRY
    )


def _row(path: Path, label: str) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    return next(line for line in lines if line.startswith(f"| {label} |"))


def test_readme_fixture_row_counts_the_buses_of_the_fixture_file() -> None:
    covered, total = _buses_in_fixtures(), len(BUS_REGISTRY)

    assert f"{covered} of {total}" in _row(ROOT / "README.md", "Buses in the shared fixture file")
    assert f"{covered} z {total}" in _row(
        ROOT / "README.pl.md", "Magistrale we wspólnym pliku fixture"
    )


def test_development_guides_name_the_pytest_modules_among_the_hil_scripts() -> None:
    modules = sorted(path.name for path in (ROOT / "tests" / "hardware_in_loop").glob("test_*.py"))
    assert modules

    for guide in ("development.md", "development.pl.md"):
        text = (ROOT / "docs" / guide).read_text(encoding="utf-8")
        assert [name for name in modules if name not in text] == [], guide
