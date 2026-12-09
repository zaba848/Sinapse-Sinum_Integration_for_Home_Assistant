"""WTP blind cover entity."""

from __future__ import annotations

from .cover_bus import SinumBusBlindCover


class SinumWtpBlindCover(SinumBusBlindCover):
    """WTP blind_controller — position, tilt when the hub reports ``current_tilt``."""

    _bus = "wtp"
    _default_model = "Sinum WTP Blind Controller"
