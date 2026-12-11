"""Links between the repository's Markdown files point at headings that exist.

GitHub turns a heading into an anchor id: lower case, punctuation (including "—") dropped, spaces turned into
"-", and "-1", "-2" appended to repeated headings. A renamed heading leaves its old anchors dead without any
warning, so every in-repository link is checked against the headings of its target file.
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = sorted([*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")])
LINK = re.compile(r"\]\(([^)#\s]*)#([^)\s]+)\)")


def _slug(heading: str) -> str:
    """GitHub heading id: lower case, keep letters, digits, '_', '-' and spaces, spaces -> '-'."""
    text = re.sub(r"`|\*\*|\[([^\]]*)\]\([^)]*\)", r"\1", heading).strip().lower()
    kept = (c for c in text if c in " -_" or unicodedata.category(c)[0] in "LMN")
    return "".join(kept).replace(" ", "-")


def _headings(path: Path) -> set[str]:
    out: set[str] = set()
    fenced = False
    for line in path.read_text(encoding="utf-8").splitlines():
        fenced ^= line.lstrip().startswith("```")
        match = None if fenced else re.match(r"#{1,6} (.+)", line)
        if match:
            base = slug = _slug(match.group(1))
            n = 0
            while slug in out:
                n += 1
                slug = f"{base}-{n}"
            out.add(slug)
    return out


def test_slugs_follow_github():
    assert _slug("Step 3 — Real-Time Updates (Enabled by Default)") == (
        "step-3--real-time-updates-enabled-by-default"
    )
    assert _slug("MQTT — most w czasie rzeczywistym (wariant awaryjny)") == (
        "mqtt--most-w-czasie-rzeczywistym-wariant-awaryjny"
    )
    assert _slug("`sinum.run_scene` and **buttons**") == "sinumrun_scene-and-buttons"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_in_repo_anchors_exist(doc: Path) -> None:
    broken = []
    for target, anchor in LINK.findall(doc.read_text(encoding="utf-8")):
        if target.startswith("http"):
            continue
        path = (doc.parent / target) if target else doc
        if path.suffix == ".md" and path.exists() and anchor not in _headings(path):
            broken.append(f"{target}#{anchor}")
    assert broken == []
