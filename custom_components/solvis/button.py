"""Buttons for Solvis."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SolvisConfigEntry
from .api import SolvisPortalError
from .const import CONF_ALLOW_WRITE
from .coordinator import SolvisCoordinator
from .entity import SolvisEntity
from .local import REG_REHEAT
from .modbus import ModbusError


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolvisConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up buttons."""
    if not entry.options.get(CONF_ALLOW_WRITE, True):
        return
    async_add_entities([SolvisReheatButton(entry.runtime_data.coordinator)])


class SolvisReheatButton(SolvisEntity, ButtonEntity):
    """Start domestic hot water reheating."""

    _attr_name = "Warmwasser nachheizen"
    _attr_icon = "mdi:water-boiler"
    _uses_local = True

    def __init__(self, coordinator: SolvisCoordinator) -> None:
        super().__init__(coordinator, "reheat")

    _attr_extra_state_attributes = {"solvis_key": "reheat"}

    async def async_press(self) -> None:
        if self.coordinator.local_ok:
            try:
                await self.coordinator.local.async_write(REG_REHEAT, 1)
                return
            except ModbusError:
                pass  # try the portal
        try:
            await self.coordinator.client.activate_reheating(self.coordinator.device_id)
        except SolvisPortalError as err:
            raise HomeAssistantError(f"Nachheizen konnte nicht gestartet werden: {err}") from err
