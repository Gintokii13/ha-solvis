"""Base entity for Solvis."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_DEVICE_LABEL, DOMAIN
from .coordinator import SolvisCoordinator


class SolvisEntity(CoordinatorEntity[SolvisCoordinator]):
    """Common device info and naming."""

    _attr_has_entity_name = True
    # Entities whose value can come from the local Modbus poll.
    _uses_local = False

    def __init__(self, coordinator: SolvisCoordinator, key: str) -> None:
        super().__init__(coordinator)
        device_id = coordinator.device_id
        self._attr_unique_id = f"{device_id}_{key}"
        version = coordinator.data.version if coordinator.data else None
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            manufacturer="Solvis",
            model="SolvisControl 3",
            name=coordinator.config_entry.data.get(CONF_DEVICE_LABEL) or "Solvis",
            sw_version=str(version) if version else None,
            configuration_url="https://www.solvisportal.de",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._uses_local and self.coordinator.local:
            self.async_on_remove(self.coordinator.local.async_add_listener(self._handle_coordinator_update))

    @property
    def available(self) -> bool:
        return super().available or (self._uses_local and self.coordinator.local_ok)
