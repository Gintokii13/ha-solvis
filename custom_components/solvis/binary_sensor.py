"""Binary sensors for Solvis."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SolvisConfigEntry
from .coordinator import SolvisCoordinator
from .entity import SolvisEntity
from .local import REG_DIGIN_ERROR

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
    if coordinator.local:
        entities.append(SolvisDigInErrorSensor(coordinator))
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
        item = self.coordinator.io_item(self._key)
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


class SolvisDigInErrorSensor(SolvisEntity, BinarySensorEntity):
    """Fault reported on a digital input (fuse, burner, safety thermostat, pressure ...)."""

    _attr_name = "Störung Digitaleingang"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _uses_local = True

    def __init__(self, coordinator: SolvisCoordinator) -> None:
        super().__init__(coordinator, "local_digin_error")

    @property
    def available(self) -> bool:
        return self.coordinator.local_ok

    def _raw(self) -> int | None:
        return self.coordinator.local.data.inputs.get(REG_DIGIN_ERROR) if self.coordinator.local_ok else None

    @property
    def is_on(self) -> bool | None:
        raw = self._raw()
        # The fault flags sit in the high byte.
        return None if raw is None else bool((raw >> 8) & 0xFF)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"solvis_key": "local_digin_error", "raw": self._raw()}
