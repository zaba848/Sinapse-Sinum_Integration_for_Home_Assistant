"""Hub-level commands shared by the restart button and the reboot service."""

from __future__ import annotations

from homeassistant.exceptions import HomeAssistantError

from .api import SinumAuthError, SinumClient, SinumConnectionError, SinumNotSupportedError


async def reboot_hub(client: SinumClient) -> None:
    """Restart the hub and turn client errors into messages Home Assistant can show."""
    try:
        await client.reboot_hub()
    except SinumNotSupportedError as err:
        raise HomeAssistantError("This Sinum hub does not support restarting over the API") from err
    except (SinumAuthError, SinumConnectionError) as err:
        raise HomeAssistantError(f"Could not restart the Sinum hub: {err}") from err
