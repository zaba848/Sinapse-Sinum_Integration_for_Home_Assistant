"""Service calls shown in the README and docs must use fields the service accepts.

The README and the real-time guide showed ``mqtt_scene_id`` for ``sinum.upload_mqtt_bridge``. The service field is
``scene_id`` and the schema rejects unknown keys, so a user who copied the example got an error.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
SERVICES: dict[str, Any] = yaml.safe_load(
    (ROOT / "custom_components" / "sinum" / "services.yaml").read_text(encoding="utf-8")
)
DOCS = sorted([*ROOT.glob("README*.md"), *(ROOT / "docs").glob("*.md")])
_YAML_BLOCK = re.compile(r"```ya?ml\n(.*?)```", re.S)


def _service_calls(node: Any) -> list[tuple[str, Any]]:
    calls: list[tuple[str, Any]] = []
    if isinstance(node, dict):
        service = node.get("service") or node.get("action")
        if isinstance(service, str) and service.startswith("sinum."):
            calls.append((service.removeprefix("sinum."), node.get("data") or {}))
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            calls.extend(_service_calls(child))
    return calls


def _block_calls(block: str) -> list[tuple[str, Any]]:
    try:
        return _service_calls(yaml.safe_load(block))
    except yaml.YAMLError:
        return [("<unparsable YAML>", {})] if "sinum." in block else []


def _doc_calls() -> list[tuple[str, str, Any]]:
    return [
        (doc.name, service, data)
        for doc in DOCS
        for block in _YAML_BLOCK.findall(doc.read_text(encoding="utf-8"))
        for service, data in _block_calls(block)
    ]


def _unknown_fields(service: str, data: Any) -> list[str]:
    if service not in SERVICES:
        return ["<unknown service>"]
    if not isinstance(data, dict):
        return ["<data is not a mapping>"]
    return sorted(set(data) - set((SERVICES[service] or {}).get("fields") or {}))


def test_docs_show_sinum_service_calls() -> None:
    """The field check below must not pass because the block search found nothing."""
    assert len(_doc_calls()) >= 15


def test_service_examples_in_docs_use_real_fields() -> None:
    wrong = [
        (doc, service, _unknown_fields(service, data))
        for doc, service, data in _doc_calls()
        if _unknown_fields(service, data)
    ]

    assert wrong == []
