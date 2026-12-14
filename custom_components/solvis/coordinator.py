"""Data update coordinator for the Solvis integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import SolvisAuthError, SolvisPortalClient, SolvisPortalError
from .const import (
    DOMAIN,
    EVENTS_LOOKBACK_SECONDS,
    FAST_INTERVAL,
    IO_LOOKBACK_SECONDS,
    SLOW_INTERVAL,
    SUMS_LOOKBACK_SECONDS,
)
from .definitions import (
    Channel,
    Definitions,
    ParameterModel,
    ParameterValue,
    Version,
    counter_channels,
    logging_columns,
)
from .local import POWER_CHANNELS, SolvisLocalCoordinator, io_value
from .modbus import ModbusError

_LOGGER = logging.getLogger(__name__)


@dataclass
class SolvisData:
    """Everything the entities need."""

    version: Version | None = None
    io_timestamp: int | None = None
    io_values: dict[str, tuple[Channel, Any]] = field(default_factory=dict)
    io_raw: dict[str, Any] | None = None
    counters: dict[str, tuple[Channel, Any]] = field(default_factory=dict)
    counters_today: dict[str, Any] = field(default_factory=dict)
    counters_timestamp: int | None = None
    counters_raw: list[dict[str, Any]] = field(default_factory=list)
    parameters: ParameterModel | None = None
    parameters_raw: dict[str, Any] | None = None
    timeframes_raw: dict[str, Any] | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    signals: dict[str, Any] = field(default_factory=dict)


class SolvisCoordinator(DataUpdateCoordinator[SolvisData]):
    """Polls the SolvisPortal."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: SolvisPortalClient,
        device_id: str,
        defs: Definitions,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} portal",
            update_interval=FAST_INTERVAL,
        )
        self.client = client
        self.device_id = device_id
        self.defs = defs
        self._slow_due = 0.0
        self.data = SolvisData()
        self.local: SolvisLocalCoordinator | None = None

    @property
    def local_ok(self) -> bool:
        """Local Modbus data is configured and current."""
        return bool(self.local and self.local.last_update_success and self.local.data)

    @property
    def parameters(self) -> ParameterModel | None:
        """Parameters, read locally when possible."""
        if self.local_ok and self.local.data.model and self.local.data.model.values:
            return self.local.data.model
        return self.data.parameters if self.data else None

    def io_item(self, key: str) -> tuple[Channel, Any] | None:
        """A logging value; the local register wins over the minute-old portal row."""
        item = self.data.io_values.get(key) if self.data else None
        if item is not None and self.local_ok:
            value = io_value(item[0], self.local.data.inputs)
            # shortcut: a local 0 against a non-zero portal power is taken as "register not fed";
            # right after the heat pump stops the portal shows its last value for up to a minute.
            unfed = value == 0 and item[1] and item[0].id in POWER_CHANNELS
            if value is not None and not unfed:
                return item[0], value
        return item

    async def async_set_parameter(self, param: ParameterValue, raw: int, portal_ok: bool) -> None:
        """Write a parameter locally; fall back to the portal where it allows the change."""
        if self.local_ok:
            mapping = param.type.get("mapping") or {}
            local_raw = raw
            if mapping.get("type") == "masked":
                # The register carries more settings; keep the bits outside the mask.
                current = self.local.data.params.get(param.group * 256 + param.index, 0)
                mask = int(mapping["mask"])
                local_raw = (current & ~mask) | (raw & mask)
            try:
                await self.local.async_write(param.group * 256 + param.index, local_raw)
                return
            except ModbusError as err:
                if not portal_ok:
                    raise HomeAssistantError(f"Solvis hat die Änderung abgelehnt: {err}") from err
                _LOGGER.debug("Local write of %s failed (%s), using the portal", param.id, err)
        if not portal_ok:
            raise HomeAssistantError("Dieser Wert lässt sich nur lokal (Modbus) ändern")
        try:
            await self.client.set_parameters(self.device_id, [(param.id, raw)])
        except SolvisPortalError as err:
            raise HomeAssistantError(f"Solvis-Portal hat die Änderung abgelehnt: {err}") from err
        self.request_slow_refresh()
        await self.async_request_refresh()

    def request_slow_refresh(self) -> None:
        """Fetch parameters/time programs on the next update."""
        self._slow_due = 0.0

    async def _async_update_data(self) -> SolvisData:
        data = self.data if self.data is not None else SolvisData()
        now = int(time.time())
        try:
            if time.monotonic() >= self._slow_due:
                await self._update_slow(data, now)
                self._slow_due = time.monotonic() + SLOW_INTERVAL.total_seconds()
            await self._update_io(data, now)
            await self._update_sums(data, now)
            await self._update_signals(data)
        except SolvisAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SolvisPortalError as err:
            raise UpdateFailed(str(err)) from err
        return data

    async def _update_slow(self, data: SolvisData, now: int) -> None:
        params = await self.client.get_parameters(self.device_id)
        data.parameters_raw = params
        if params:
            version = Version.parse(params.get("deviceVersion")) or data.version
            data.version = version
            model = ParameterModel(self.defs, version)
            model.update(params.get("parameterRows", []))
            data.parameters = model
        try:
            data.timeframes_raw = await self.client.get_timeframes(self.device_id)
        except SolvisPortalError as err:
            _LOGGER.debug("Time programs not available: %s", err)
        try:
            data.events = await self.client.get_events(self.device_id, now - EVENTS_LOOKBACK_SECONDS)
        except SolvisPortalError as err:
            _LOGGER.debug("Events not available: %s", err)

    def context(self, data: SolvisData) -> dict[str, Any]:
        """Conditions of the installed system (heat pump, heating circuits ...)."""
        return self._context(data)

    def _context(self, data: SolvisData) -> dict[str, Any]:
        return data.parameters.context() if data.parameters else {}

    async def _update_io(self, data: SolvisData, now: int) -> None:
        rows = await self.client.get_io_data(self.device_id, now - IO_LOOKBACK_SECONDS, now)
        if not rows:
            return
        row = max(rows, key=lambda r: r.get("timestamp", 0))
        values = row.get("values") or []
        version = Version.parse(row.get("deviceVersion")) or data.version
        data.version = version
        columns = logging_columns(self.defs, version, self._context(data), len(values))
        result: dict[str, tuple[Channel, Any]] = {}
        for column, raw in zip(columns, values, strict=False):
            if column is None:
                continue
            key = column.key
            if key in result:
                key = f"{key}_{column.id}"
            result[key] = (column, column.scale(raw))
        data.io_values = result
        data.io_timestamp = int(row.get("timestamp", 0))
        data.io_raw = row

    async def _update_sums(self, data: SolvisData, now: int) -> None:
        tz = str(dt_util.get_default_time_zone())
        rows = await self.client.get_sums(self.device_id, now - SUMS_LOOKBACK_SECONDS, now, tz)
        if not rows:
            return
        rows.sort(key=lambda r: r.get("timestamp", 0))
        latest = rows[-1]
        channels = counter_channels(self.defs, data.version, self._context(data))
        values = latest.get("data") or []
        if len(values) != len(channels):
            _LOGGER.warning(
                "Counter row has %s values but the model defines %s counters; values may be misassigned",
                len(values),
                len(channels),
            )
        midnight = int(dt_util.start_of_local_day().timestamp())
        baseline = next((r for r in rows if r.get("timestamp", 0) >= midnight - 120), None)
        base_values = (baseline or {}).get("data") or []
        result: dict[str, tuple[Channel, Any]] = {}
        today: dict[str, Any] = {}
        for index, (channel, raw) in enumerate(zip(channels, values, strict=False)):
            invalid = raw == 0xFFFFFFFF if channel.data_type == "uint32" else raw == 0xFFFF
            result[channel.key] = (channel, None if invalid else channel.scale(raw))
            if not invalid and index < len(base_values) and raw >= base_values[index]:
                today[channel.key] = channel.scale(raw - base_values[index])
        data.counters = result
        data.counters_today = today
        data.counters_timestamp = int(latest.get("timestamp", 0))
        data.counters_raw = rows[-3:]

    async def _update_signals(self, data: SolvisData) -> None:
        end = dt_util.utcnow()
        try:
            data.signals = await self.client.get_signals(self.device_id, end - timedelta(hours=6), end)
        except SolvisPortalError as err:
            _LOGGER.debug("Signals not available: %s", err)

    @property
    def io_time(self) -> datetime | None:
        """Timestamp of the latest logging row."""
        if not self.data or not self.data.io_timestamp:
            return None
        return dt_util.utc_from_timestamp(self.data.io_timestamp)
