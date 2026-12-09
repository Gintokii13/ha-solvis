"""Switches for Solvis (local Modbus only)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SolvisConfigEntry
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
    """Set up switches."""
    if entry.options.get(CONF_ALLOW_WRITE, True) and entry.runtime_data.coordinator.local:
        async_add_entities([SolvisReheatSwitch(entry.runtime_data.coordinator)])


class SolvisReheatSwitch(SolvisEntity, SwitchEntity):
    """Domestic hot water reheating, started and stopped directly at the controller."""

    _attr_name = "Warmwasser Nachheizung"
    _attr_icon = "mdi:water-boiler"
    _attr_extra_state_attributes = {"solvis_key": "local_reheat"}
    _uses_local = True

    def __init__(self, coordinator: SolvisCoordinator) -> None:
        super().__init__(coordinator, "local_reheat")

    @property
    def available(self) -> bool:
        return self.coordinator.local_ok

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.local_ok:
            return None
        return self.coordinator.local.data.params.get(REG_REHEAT) == 1

    async def _write(self, value: int) -> None:
        try:
            await self.coordinator.local.async_write(REG_REHEAT, value)
        except ModbusError as err:
            raise HomeAssistantError(f"Solvis hat das Nachheizen nicht angenommen: {err}") from err

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(0)
