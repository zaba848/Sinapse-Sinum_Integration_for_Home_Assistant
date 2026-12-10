"""Find a parent device in the coordinator's parent-devices list."""

from __future__ import annotations

from typing import Any


def find_parent(
    parents: list[dict[str, Any]], parent_class: str, parent_id: Any
) -> dict[str, Any] | None:
    """The parent of this class and id.

    The list holds the parents of every bus and an id is unique only within one class: a hub with an
    alarm system, modules and video parents has several parents with id 1.
    """
    key = (parent_class, parent_id)
    return next((p for p in parents if (p.get("class", "device"), p.get("id")) == key), None)
