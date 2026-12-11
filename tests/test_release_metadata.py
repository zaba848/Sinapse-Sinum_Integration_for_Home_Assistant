"""Release metadata consistency checks."""

from __future__ import annotations

import json
import re
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "custom_components" / "sinum" / "manifest.json"
PYPROJECT = ROOT / "pyproject.toml"
README_FILES = (ROOT / "README.md", ROOT / "README.pl.md")
CHANGELOG = ROOT / "CHANGELOG.md"
SECURITY = ROOT / "SECURITY.md"


def _manifest_version() -> str:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]


def test_manifest_and_pyproject_versions_match() -> None:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    assert project["project"]["version"] == _manifest_version()


def test_readme_version_badges_match_manifest() -> None:
    version = _manifest_version()
    for readme in README_FILES:
        text = readme.read_text(encoding="utf-8")
        assert f"-{version}-blue.svg" in text
        assert "-0.7.5-blue.svg" not in text


def test_changelog_has_current_release_section() -> None:
    version = _manifest_version()
    text = CHANGELOG.read_text(encoding="utf-8")
    assert re.search(rf"^## \[{re.escape(version)}\] ", text, flags=re.MULTILINE)


def test_security_policy_mentions_current_minor_line() -> None:
    version = _manifest_version()
    major, minor, _patch = version.split(".", maxsplit=2)
    text = SECURITY.read_text(encoding="utf-8")
    assert f"{major}.{minor}.x" in text


# The newest Home Assistant APIs the integration uses (camera WebRTC `RTCIceCandidateInit`,
# `ClimateEntityFeature.SWING_HORIZONTAL_MODE`) first shipped in 2024.12.0: an older install cannot load it.
NEWEST_HA_API_USED = (2024, 12, 0)
HACS = ROOT / "hacs.json"


def _minimum_home_assistant() -> str:
    return json.loads(HACS.read_text(encoding="utf-8"))["homeassistant"]


def test_minimum_home_assistant_is_the_same_everywhere() -> None:
    minimum = _minimum_home_assistant()
    assert json.loads(MANIFEST.read_text(encoding="utf-8"))["homeassistant"] == minimum
    short = ".".join(minimum.split(".")[:2])
    for readme in README_FILES:
        assert f"Home%20Assistant-{short}%2B-blue.svg" in readme.read_text(encoding="utf-8")
    for doc in ("docs/installation.md", "docs/installation.pl.md"):
        assert f"| Home Assistant | {short} |" in (ROOT / doc).read_text(encoding="utf-8")


def test_minimum_home_assistant_has_every_api_the_integration_uses() -> None:
    declared = tuple(int(part) for part in _minimum_home_assistant().split("."))
    assert declared >= NEWEST_HA_API_USED
