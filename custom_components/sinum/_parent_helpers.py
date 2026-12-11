"""Find a parent device in the coordinator's parent-devices list."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

_ParentKey = tuple[Any, Any]


def _key(parent: dict[str, Any]) -> _ParentKey:
    return (parent.get("class", "device"), parent.get("id"))


def _build_index(parents: Iterable[dict[str, Any]]) -> dict[_ParentKey, dict[str, Any]] | None:
    index: dict[_ParentKey, dict[str, Any]] = {}
    try:
        for parent in parents:
            index.setdefault(_key(parent), parent)
    except TypeError:  # an id that cannot be hashed: this list keeps the scan
        return None
    return index


class ParentDevices(list[dict[str, Any]]):
    """The hub's parent devices with an index by (class, id), built when the coordinator stores them.

    Every parent entity looks up its parent on every WebSocket frame, so a scan made a frame cost the
    square of the number of parents. The coordinator replaces the list on each refresh and never edits
    it in place, so the index cannot go stale.
    """

    def __init__(self, parents: Iterable[dict[str, Any]] = ()) -> None:
        super().__init__(parents)
        self.by_key = _build_index(self)


def _index_of(parents: list[dict[str, Any]]) -> dict[_ParentKey, dict[str, Any]] | None:
    return parents.by_key if isinstance(parents, ParentDevices) else None


def _scan(parents: list[dict[str, Any]], key: _ParentKey) -> dict[str, Any] | None:
    return next((p for p in parents if _key(p) == key), None)


def find_parent(
    parents: list[dict[str, Any]], parent_class: str, parent_id: Any
) -> dict[str, Any] | None:
    """The parent of this class and id; the first one when the hub lists a key twice.

    The list holds the parents of every bus and an id is unique only within one class: a hub with an
    alarm system, modules and video parents has several parents with id 1.
    """
    key = (parent_class, parent_id)
    index = _index_of(parents)
    if index is None:
        return _scan(parents, key)
    try:
        return index.get(key)
    except TypeError:  # the id asked for cannot be hashed
        return _scan(parents, key)
