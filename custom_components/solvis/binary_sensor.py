"""Binary sensors for Solvis."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SolvisConfigEntry
from .coordinator import SolvisCoordinator
from .entity import SolvisEntity

# Logging keys whose value > 0 means "running".
_RUNNING_KEYS = {
    "heatingElementStage": "Heizpatrone aktiv",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolvisConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors."""
    coordinator = entry.runtime_data.coordinator
    entities: list[BinarySensorEntity] = [
        SolvisRunningSensor(coordinator, key, name)
        for key, name in _RUNNING_KEYS.items()
        if key in coordinator.data.io_values
    ]
    entities.append(SolvisReheatingSensor(coordinator))
    async_add_entities(entities)


class SolvisRunningSensor(SolvisEntity, BinarySensorEntity):
    """On while a logging value is above zero."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: SolvisCoordinator, key: str, name: str) -> None:
        super().__init__(coordinator, f"running_{key}")
        self._key = key
        self._attr_name = name

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        return {"solvis_key": f"running_{self._key}"}

    @property
    def is_on(self) -> bool | None:
        item = self.coordinator.data.io_values.get(self._key)
        if item is None or item[1] is None:
            return None
        return item[1] > 0


class SolvisReheatingSensor(SolvisEntity, BinarySensorEntity):
    """Domestic hot water reheating active (from the logging row extras)."""

    _attr_name = "Warmwasser-Nachheizung aktiv"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: SolvisCoordinator) -> None:
        super().__init__(coordinator, "reheating_active")

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        return {"solvis_key": "reheating_active"}

    @property
    def is_on(self) -> bool | None:
        row = self.coordinator.data.io_raw
        if not row:
            return None
        return bool((row.get("extra") or {}).get("rh"))
