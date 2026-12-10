"""Custom device module blind cover entity."""

from __future__ import annotations

from ._bus_registry import CDM_BUS
from .cover_bus import SinumBusBlindCover


class SinumCdmBlindCover(SinumBusBlindCover):
    """Custom device module blind_controller — position, tilt when the module reports it."""

    _bus = CDM_BUS
    _default_model = "Sinum Custom Device Module Blind Controller"
