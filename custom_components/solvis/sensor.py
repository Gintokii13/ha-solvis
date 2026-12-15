"""Sensors for Solvis."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import SolvisConfigEntry
from .const import WRITABLE_USER_LEVELS
from .coordinator import SolvisCoordinator
from .definitions import EVENT_ACTIVATED, Channel, Definitions, ParameterValue
from .entity import SolvisEntity
from .local import REG_EM_STATUS, REG_HC, REG_MESSAGES, REG_VERSION_NBG, REG_VERSION_SC, format_version

_UNIT_MAP: dict[str, tuple[str | None, SensorDeviceClass | None]] = {
    "°C": (UnitOfTemperature.CELSIUS, SensorDeviceClass.TEMPERATURE),
    "K": (UnitOfTemperature.KELVIN, None),
    "W": (UnitOfPower.WATT, SensorDeviceClass.POWER),
    "kW": (UnitOfPower.KILO_WATT, SensorDeviceClass.POWER),
    "kWh": (UnitOfEnergy.KILO_WATT_HOUR, SensorDeviceClass.ENERGY),
    "bar": (UnitOfPressure.BAR, SensorDeviceClass.PRESSURE),
    "V": (UnitOfElectricPotential.VOLT, SensorDeviceClass.VOLTAGE),
    "%": (PERCENTAGE, None),
    "l/min": (UnitOfVolumeFlowRate.LITERS_PER_MINUTE, SensorDeviceClass.VOLUME_FLOW_RATE),
    "l/h": (UnitOfVolumeFlowRate.LITERS_PER_HOUR, SensorDeviceClass.VOLUME_FLOW_RATE),
    "h": (UnitOfTime.HOURS, SensorDeviceClass.DURATION),
}

# Logging groups worth showing by default even when currently zero.
_DEFAULT_IO_GROUPS = {"heatPump", "heatingElement", "pv2Heat", "temperature"}

# Values used by the schema card; always enabled.
CARD_KEYS = {
    "pumpHc1",
    "pumpCirculation",
    "pumpHotWater",
    "volumeFlowHotWater",
    "loadPumpHeatPump",
    "statusHp",
    "heatingElementStage",
    "pv2HeatPower",
    "pumpHc2",
    "pumpHc3",
    "burnerPower",
    "boiler",
    "pumpSolar1",
}


def _special(channel: Channel, value: Any) -> str | None:
    if value is None or not channel.special_values:
        return None
    for key, label in channel.special_values.items():
        try:
            if abs(float(key) - float(value)) < 1e-6:
                return label
        except (TypeError, ValueError):
            continue
    return None


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SolvisConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    coordinator = entry.runtime_data.coordinator
    defs = entry.runtime_data.defs
    data = coordinator.data
    entities: list[SensorEntity] = []

    relay_names = {c.name for c, _v in data.io_values.values() if not 44 <= c.id <= 48}
    for key, (channel, value) in data.io_values.items():
        sensor = SolvisIoSensor(coordinator, key, channel, value)
        if 44 <= channel.id <= 48 and channel.name in relay_names:
            sensor._attr_name = f"{channel.name} Drehzahl"  # analog output O1-O5 next to its relay
        entities.append(sensor)
    for key, (channel, _value) in data.counters.items():
        entities.append(SolvisCounterSensor(coordinator, key, channel))
    if coordinator.parameters:
        for param in coordinator.parameters.values.values():
            if not param.ui.get("label") or param.ui.get("show") is False:
                continue
            entities.append(SolvisParameterSensor(coordinator, defs, param))
    for name, series in (data.signals or {}).items():
        if isinstance(series, list):
            entities.append(SolvisSignalSensor(coordinator, name))
    entities.append(SolvisEventSensor(coordinator))
    entities.append(SolvisLastDataSensor(coordinator))
    if coordinator.local:
        entities += [
            SolvisLocalSensor(coordinator, "firmware_sc", "Firmware SC", REG_VERSION_SC, format_version),
            SolvisLocalSensor(coordinator, "firmware_nbg", "Firmware NBG", REG_VERSION_NBG, format_version),
            SolvisLocalSensor(coordinator, "messages", "Anzahl Meldungen", REG_MESSAGES, int),
        ]
        # Newer firmware only; created when the controller answered them at start-up.
        inputs = coordinator.local.data.inputs if coordinator.local_ok else {}
        for offset, (key, name, unit) in enumerate(_HC_VALUES):
            if REG_HC + offset in inputs:
                sensor = SolvisLocalSensor(coordinator, key, name, REG_HC + offset, _tenth, unit)
                # Only measured with a SolvisLeo; other systems report estimates or nothing.
                sensor._attr_entity_registry_enabled_default = False
                entities.append(sensor)
        if REG_EM_STATUS in inputs:
            entities.append(
                SolvisLocalSensor(coordinator, "em_status", "Energiemanager Verbindung", REG_EM_STATUS, int)
            )
    async_add_entities(entities)


class SolvisIoSensor(SolvisEntity, SensorEntity):
    """A logging value: local register if configured, else the portal row (minute resolution)."""

    _uses_local = True

    def __init__(self, coordinator: SolvisCoordinator, key: str, channel: Channel, value: Any) -> None:
        super().__init__(coordinator, f"io_{key}")
        self._key = key
        self._attr_name = channel.name
        unit, device_class = _UNIT_MAP.get(channel.unit or "", (channel.unit, None))
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        if device_class != SensorDeviceClass.ENERGY:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        if channel.decimals:
            self._attr_suggested_display_precision = channel.decimals
        if "pump" in key.lower():
            self._attr_icon = "mdi:pump"
        unused = _special(channel, value) is not None or (
            value in (0, None) and channel.io_group not in _DEFAULT_IO_GROUPS
        )
        self._attr_entity_registry_enabled_default = key in CARD_KEYS or not unused

    def _current(self) -> tuple[Channel, Any] | None:
        return self.coordinator.io_item(self._key)

    @property
    def native_value(self) -> Any:
        item = self._current()
        if item is None:
            return None
        channel, value = item
        if _special(channel, value) is not None:
            return None
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        item = self._current()
        if item is None:
            return None
        label = _special(*item)
        attrs: dict[str, Any] = {"solvis_key": self._key, "portal_id": item[0].id}
        if label:
            attrs["status"] = label
        return attrs


class SolvisCounterSensor(SolvisEntity, SensorEntity):
    """A cumulative counter from the portal (energy, run time, starts)."""

    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, coordinator: SolvisCoordinator, key: str, channel: Channel) -> None:
        super().__init__(coordinator, f"sum_{key}")
        self._key = key
        self._attr_name = channel.name
        unit, device_class = _UNIT_MAP.get(channel.unit or "", (channel.unit, None))
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class
        if device_class == SensorDeviceClass.ENERGY:
            self._attr_suggested_display_precision = 2
        if channel.unit is None:
            self._attr_icon = "mdi:counter"

    @property
    def native_value(self) -> Any:
        item = self.coordinator.data.counters.get(self._key)
        return item[1] if item else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "solvis_key": f"sum_{self._key}",
            "today": self.coordinator.data.counters_today.get(self._key),
        }


class SolvisParameterSensor(SolvisEntity, SensorEntity):
    """Read-only view of a control parameter."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _uses_local = True

    def __init__(self, coordinator: SolvisCoordinator, defs: Definitions, param: ParameterValue) -> None:
        super().__init__(coordinator, f"param_{param.id}")
        self._defs = defs
        self._id = param.id
        self._attr_name = f"Parameter {defs.parameter_label(param.ui.get('label'), param.id)}"
        unit = param.type.get("unit")
        if param.type.get("class") == "range" and unit:
            mapped, device_class = _UNIT_MAP.get(unit, (unit, None))
            self._attr_native_unit_of_measurement = mapped
            if device_class not in (SensorDeviceClass.ENERGY, SensorDeviceClass.DURATION):
                self._attr_device_class = device_class

    @property
    def native_value(self) -> Any:
        params = self.coordinator.parameters
        if params is None or self._id not in params.values:
            return None
        param = params.values[self._id]
        if param.type.get("class") == "enum" and isinstance(param.value, str):
            return self._defs.enum_label(param.value)
        return param.value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        params = self.coordinator.parameters
        if params is None or self._id not in params.values:
            return None
        param = params.values[self._id]
        return {
            "solvis_key": f"param_{param.id}",
            "parameter_id": param.id,
            "row": f"{param.group}/{param.index}",
            "raw": param.raw,
            "access_level": param.ui.get("user"),
            "writable": param.ui.get("user") in WRITABLE_USER_LEVELS,
        }


class SolvisSignalSensor(SolvisEntity, SensorEntity):
    """Latest value of a device signal."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SolvisCoordinator, name: str) -> None:
        super().__init__(coordinator, f"signal_{name}")
        self._signal = name
        self._attr_translation_key = None
        self._attr_name = f"Signal {name}"

    @property
    def native_value(self) -> Any:
        series = (self.coordinator.data.signals or {}).get(self._signal)
        if not isinstance(series, list) or not series:
            return None
        latest = max(series, key=lambda item: item.get("timestamp", ""))
        return latest.get("value")


def _is_active(event: dict[str, Any]) -> bool:
    """Whether a raw event marks a message coming (not going or acknowledged)."""
    data = event.get("data") or []
    return len(data) > 3 and data[3] == EVENT_ACTIVATED


class SolvisEventSensor(SolvisEntity, SensorEntity):
    """Most recent device event (message)."""

    _attr_name = "Letzte Meldung"
    _attr_icon = "mdi:message-alert-outline"

    def __init__(self, coordinator: SolvisCoordinator) -> None:
        super().__init__(coordinator, "last_event")

    def _events(self) -> list[dict[str, Any]]:
        return sorted(self.coordinator.data.events or [], key=lambda e: e.get("timestamp", 0), reverse=True)

    def _text(self, event: dict[str, Any]) -> str:
        return self.coordinator.defs.describe_event(event.get("data") or [], self.coordinator.data.version)

    @property
    def native_value(self) -> Any:
        events = self._events()
        return self._text(events[0]) if events else "keine"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        events = self._events()
        day_ago = dt_util.utcnow().timestamp() - 24 * 3600
        return {
            # shortcut: the portal query is capped at 50 events, so both counts saturate there.
            "count_14_days": len(events),
            "count_24h": sum(
                1 for e in events
                if e.get("timestamp", 0) >= day_ago and _is_active(e)
            ),
            "active": bool(events) and _is_active(events[0]),
            "events": [
                {
                    "time": dt_util.utc_from_timestamp(e.get("timestamp", 0)).isoformat(),
                    "code": (e.get("data") or [None])[0],
                    "text": self._text(e),
                    "active": _is_active(e),
                    "data": e.get("data"),
                }
                for e in events[:10]
            ],
        }


class SolvisLastDataSensor(SolvisEntity, SensorEntity):
    """Timestamp of the most recent logging row in the portal."""

    _attr_name = "Letzte Portaldaten"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SolvisCoordinator) -> None:
        super().__init__(coordinator, "last_data")

    _attr_extra_state_attributes = {"solvis_key": "last_data"}

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.io_time

    @callback
    def _handle_coordinator_update(self) -> None:
        super()._handle_coordinator_update()


_HC_VALUES = (
    ("hc_flow", "Heizkreis Vorlauf", "°C"),
    ("hc_return", "Heizkreis Rücklauf", "°C"),
    ("hc_spread", "Heizkreis Spreizung", "K"),
    ("hc_volume_flow", "Heizkreis Volumenstrom", "l/min"),
    ("hc_power", "Heizkreis Leistung", "kW"),
)


def _tenth(raw: int) -> float:
    return round(raw * 0.1, 1)


class SolvisLocalSensor(SolvisEntity, SensorEntity):
    """A register only available locally; diagnostic unless it has a unit."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _uses_local = True

    def __init__(
        self, coordinator: SolvisCoordinator, key: str, name: str, register: int, convert: Any, unit: str | None = None
    ) -> None:
        super().__init__(coordinator, f"local_{key}")
        self._attr_name = name
        if unit:
            self._attr_entity_category = None
            self._attr_native_unit_of_measurement, self._attr_device_class = _UNIT_MAP[unit]
            self._attr_state_class = SensorStateClass.MEASUREMENT
        self._register = register
        self._convert = convert
        self._attr_extra_state_attributes = {"solvis_key": f"local_{key}", "register": register}

    @property
    def available(self) -> bool:
        return self.coordinator.local_ok

    @property
    def native_value(self) -> Any:
        raw = self.coordinator.local.data.inputs.get(self._register) if self.coordinator.local_ok else None
        return None if raw is None else self._convert(raw)
