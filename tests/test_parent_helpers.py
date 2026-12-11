"""find_parent matches the parent by class and id."""

from __future__ import annotations

from custom_components.sinum._parent_helpers import find_parent

ALARM = {"id": 1, "class": "alarm_system_parent_device"}
VIDEO = {"id": 1, "class": "video_parent_device"}


def test_matches_class_and_id():
    assert find_parent([ALARM, VIDEO], "video_parent_device", 1) is VIDEO
    assert find_parent([ALARM, VIDEO], "alarm_system_parent_device", 1) is ALARM


def test_an_id_of_another_class_is_not_a_match():
    assert find_parent([ALARM], "video_parent_device", 1) is None
    assert find_parent([], "video_parent_device", 1) is None


def test_a_parent_without_a_class_counts_as_class_device():
    bare = {"id": 7}
    assert find_parent([bare], "device", 7) is bare


# A list as the coordinator stores it: classes share ids, a duplicate key, keys with a missing or None part.
PARENTS = [
    ALARM,
    VIDEO,
    {"id": 1, "class": "wtp_parent_device"},
    {"id": 109, "class": "sbus_parent_device"},
    {"id": 109, "class": "sbus_parent_device", "name": "a duplicate key: the first one wins"},
    {"id": 7},
    {"id": 8, "class": None},
    {"id": None, "class": "tech_parent_device"},
    {"id": "1", "class": "wtp_parent_device"},
    {"class": "modbus_parent_device"},
]
LOOKUPS = [(p.get("class", "device"), p.get("id")) for p in PARENTS] + [
    ("wtp_parent_device", 1.0),
    ("wtp_parent_device", True),
    ("device", 1),
    ("video_parent_device", 2),
    (None, 8),
    ("device", None),
]


def _scan(parents, parent_class, parent_id):
    """The lookup before the index: the first parent with the same class and id."""
    key = (parent_class, parent_id)
    return next((p for p in parents if (p.get("class", "device"), p.get("id")) == key), None)


def _stored(parents):
    """The list as the coordinator holds it after a refresh."""
    from custom_components.sinum.coordinator import SinumCoordinator

    coordinator = SinumCoordinator.__new__(SinumCoordinator)
    coordinator.parent_devices = parents
    return coordinator.parent_devices


class _CountingParent(dict):
    reads = 0

    def get(self, *args):
        _CountingParent.reads += 1
        return super().get(*args)


def test_a_stored_list_is_looked_up_without_scanning_it():
    # every parent entity looks up its parent on every WebSocket frame: a scan made a frame quadratic
    parents = _stored([_CountingParent(p) for p in PARENTS])
    _CountingParent.reads = 0

    for parent_class, parent_id in LOOKUPS * 10:
        find_parent(parents, parent_class, parent_id)

    assert _CountingParent.reads == 0


def test_the_index_returns_the_same_parent_as_the_scan():
    parents = _stored(PARENTS)

    for parent_class, parent_id in LOOKUPS:
        assert find_parent(parents, parent_class, parent_id) is _scan(
            PARENTS, parent_class, parent_id
        ), (parent_class, parent_id)


def test_ids_that_cannot_be_hashed_fall_back_to_the_scan():
    odd = {"id": [1], "class": "odd_parent_device"}

    with_odd = _stored([*PARENTS, odd])
    assert find_parent(with_odd, "odd_parent_device", [1]) is odd
    assert find_parent(with_odd, "video_parent_device", 1) is VIDEO

    assert find_parent(_stored(PARENTS), "odd_parent_device", [1]) is None
