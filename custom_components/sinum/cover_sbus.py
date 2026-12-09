"""SBUS blind cover entity."""

from __future__ import annotations

from .cover_bus import SinumBusBlindCover


class SinumSbusBlindCover(SinumBusBlindCover):
    """SBUS blind_controller — position + tilt (venetian blinds)."""

    _bus = "sbus"
    _default_model = "Sinum SBUS Blind Controller"
