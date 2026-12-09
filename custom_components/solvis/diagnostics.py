"""Diagnostics for Solvis: raw portal data for troubleshooting the model mapping."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from . import SolvisConfigEntry
from .const import CONF_DEVICE_ID

TO_REDACT = {CONF_EMAIL, CONF_PASSWORD, CONF_DEVICE_ID, "deviceId", "email"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: SolvisConfigEntry) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.coordinator
    data = coordinator.data
    local = coordinator.local.data if coordinator.local_ok else None
    return {
        "options": dict(entry.options),
        "local": {"inputs": local.inputs, "params": local.params} if local else None,
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "version": str(data.version) if data.version else None,
        "io_row": data.io_raw,
        "io_mapping": {key: {"id": ch.id, "value": value, "unit": ch.unit} for key, (ch, value) in data.io_values.items()},
        "counters_raw": data.counters_raw,
        "counters": {key: {"id": ch.id, "value": value, "unit": ch.unit} for key, (ch, value) in data.counters.items()},
        "parameters_raw": async_redact_data(data.parameters_raw or {}, TO_REDACT),
        "timeframes_raw": data.timeframes_raw,
        "signals": data.signals,
        "events": data.events[:20],
    }
