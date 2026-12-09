"""Writable numeric control parameters."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SolvisConfigEntry
from .const import (
    CONF_ALLOW_WRITE,
    DEFAULT_ENABLED_PARAMETERS,
    DEFAULT_ENABLED_PREFIXES,
    WRITABLE_USER_LEVELS,
)
from .coordinator import SolvisCoordinator
from .definitions import Definitions, ParameterValue
from .entity import SolvisEntity
from .sensor import _UNIT_MAP


def is_writable(param: ParameterValue, local: bool = False) -> bool:
    """Parameters end users may change.

    Through the portal: end-user level, raw value equals the shown value.
    Locally (Modbus) also the installer settings of the heating circuits and
    scaled numbers. Bit-packed numbers stay read-only.
    """
    if param.ui.get("show") is False:
        return False
    user = param.ui.get("user")
    heating = (param.ui.get("menu") or [None])[0] == "heating"
    if user not in WRITABLE_USER_LEVELS and not (local and user == "installer" and heating):
        return False
    cls = param.type.get("class")
    if cls == "enum":
        return True
    if cls == "range":
        return not param.type.get("mapping") and (local or not param.type.get("factor"))
    return False


def default_enabled(param: ParameterValue) -> bool:
    """Controls shown without enabling them first."""
    return param.id in DEFAULT_ENABLED_PARAMETERS or param.id.startswith(DEFAULT_ENABLED_PREFIXES)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolvisConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up number entities."""
    if not entry.options.get(CONF_ALLOW_WRITE, True):
        return
    coordinator = entry.runtime_data.coordinator
    params = coordinator.parameters
    if params is None:
        return
    local = coordinator.local is not None
    async_add_entities(
        SolvisParameterNumber(coordinator, entry.runtime_data.defs, param)
        for param in params.values.values()
        if is_writable(param, local) and param.type.get("class") == "range"
    )


class SolvisParameterNumber(SolvisEntity, NumberEntity):
    """A writable range parameter."""

    _attr_mode = NumberMode.BOX
    _uses_local = True

    def __init__(self, coordinator: SolvisCoordinator, defs: Definitions, param: ParameterValue) -> None:
        super().__init__(coordinator, f"set_{param.id}")
        self._param = param
        self._id = param.id
        self._portal_ok = is_writable(param)
        self._factor = float(param.type.get("factor") or 1)
        self._attr_name = defs.parameter_label(param.ui.get("label"), param.id)
        self._attr_native_min_value = float(param.type.get("min", 0)) * self._factor
        self._attr_native_max_value = float(param.type.get("max", 100)) * self._factor
        self._attr_native_step = float(param.type.get("step", 1)) * self._factor
        unit = param.type.get("unit")
        if unit:
            mapped, device_class = _UNIT_MAP.get(unit, (unit, None))
            self._attr_native_unit_of_measurement = mapped
            if device_class is not None and device_class.value in ("temperature",):
                self._attr_device_class = device_class  # type: ignore[assignment]
        self._attr_entity_registry_enabled_default = default_enabled(param)

    @property
    def native_value(self) -> float | None:
        params = self.coordinator.parameters
        if params is None or self._id not in params.values:
            return None
        value = params.values[self._id].value
        return float(value) if isinstance(value, (int, float)) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"solvis_key": f"set_{self._id}", "parameter_id": self._id}

    async def async_set_native_value(self, value: float) -> None:
        if not self._attr_native_min_value <= value <= self._attr_native_max_value:
            raise HomeAssistantError(f"{value} liegt außerhalb des erlaubten Bereichs")
        await self.coordinator.async_set_parameter(self._param, int(round(value / self._factor)), self._portal_ok)
