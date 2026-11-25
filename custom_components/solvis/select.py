"""Writable enum control parameters."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SolvisConfigEntry
from .api import SolvisPortalError
from .const import CONF_ALLOW_WRITE, DEFAULT_ENABLED_PARAMETERS
from .coordinator import SolvisCoordinator
from .definitions import Definitions, ParameterValue
from .entity import SolvisEntity
from .number import is_writable


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolvisConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up select entities."""
    if not entry.options.get(CONF_ALLOW_WRITE, True):
        return
    coordinator = entry.runtime_data.coordinator
    params = coordinator.data.parameters
    if params is None:
        return
    async_add_entities(
        SolvisParameterSelect(coordinator, entry.runtime_data.defs, param)
        for param in params.values.values()
        if is_writable(param) and param.type.get("class") == "enum"
    )


class SolvisParameterSelect(SolvisEntity, SelectEntity):
    """A writable enum parameter."""

    def __init__(self, coordinator: SolvisCoordinator, defs: Definitions, param: ParameterValue) -> None:
        super().__init__(coordinator, f"set_{param.id}")
        self._id = param.id
        self._attr_name = defs.parameter_label(param.ui.get("label"), param.id)
        self._by_label: dict[str, int] = {}
        self._by_type: dict[str, str] = {}
        for option in param.type.get("values", []):
            config = option.get("config") or {}
            if config.get("disabled") or config.get("edit"):
                continue
            label = defs.enum_label(option["type"])
            if label in self._by_label:
                label = f"{label} ({option['value']})"
            self._by_label[label] = int(option["value"])
            self._by_type.setdefault(option["type"], label)
        self._attr_options = list(self._by_label)
        self._attr_entity_registry_enabled_default = param.id in DEFAULT_ENABLED_PARAMETERS

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        return {"solvis_key": f"set_{self._id}"}

    @property
    def current_option(self) -> str | None:
        params = self.coordinator.data.parameters
        if params is None or self._id not in params.values:
            return None
        value = params.values[self._id].value
        return self._by_type.get(value) if isinstance(value, str) else None

    async def async_select_option(self, option: str) -> None:
        if option not in self._by_label:
            raise HomeAssistantError(f"Unbekannte Option {option}")
        try:
            await self.coordinator.client.set_parameters(self.coordinator.device_id, [(self._id, self._by_label[option])])
        except SolvisPortalError as err:
            raise HomeAssistantError(f"Solvis-Portal hat die Änderung abgelehnt: {err}") from err
        self.coordinator.request_slow_refresh()
        await self.coordinator.async_request_refresh()
