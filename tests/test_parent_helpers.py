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
