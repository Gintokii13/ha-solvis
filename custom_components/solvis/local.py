"""Local polling of the SolvisControl 3 over Modbus TCP.

The controller exposes its parameters as holding registers at
``group * 256 + index`` (the same group/index pairs the portal transfers),
and the live sensor values as input registers. Values decode with the same
model as the portal data, so no second register map is needed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_ALLOW_WRITE, DOMAIN, LOCAL_INTERVAL
from .definitions import Channel, Definitions, ParameterModel, Version
from .modbus import ModbusClient, ModbusError

_LOGGER = logging.getLogger(__name__)

REG_VERSION_SC = 32770
REG_VERSION_NBG = 32771
REG_DIGIN_ERROR = 33045
REG_MESSAGES = 33792
REG_REHEAT = 2322  # write 1 to start domestic hot water reheating
REG_HC = 34316  # heating circuit flow, return, spread, volume flow, power (newer firmware)
REG_EM_STATUS = 34570  # energy manager connection status (newer firmware)

INPUT_BLOCKS = (
    (32770, 2), (33024, 18), (33045, 1), (33280, 20), (33536, 18), (33792, 1), (REG_HC, 5), (REG_EM_STATUS, 1)
)

# Values Home Assistant hands to the controller (newer firmware): option key ->
# (register, kind). "temp" is one register in 0.1 °C, "power" two registers
# (high word first) in W.
INPUTS_TO_CONTROLLER: dict[str, tuple[int, str]] = {
    "room_1": (34304, "temp"),
    "room_2": (34305, "temp"),
    "room_3": (34306, "temp"),
    "em_power_to_use": (34560, "power"),
    "em_power_from_pv": (34562, "power"),
    "em_power_to_house": (34564, "power"),
    "em_power_to_net": (34566, "power"),
    "em_power_from_grid": (34568, "power"),
}

# Portal logging channel id -> (input register, factor). Factor None means the
# register holds the raw value the portal logs, scaled by the channel itself.
IO_REGISTERS: dict[int, tuple[int, float | None]] = {
    **{i: (33024 + i, None) for i in range(18)},  # S1..S18
    **{i: (33253 + i, None) for i in range(27, 41)},  # A1..A14
    **{i: (33250 + i, 0.1) for i in range(44, 49)},  # O1..O5 in 0.1 %
    229: (33545, None),  # heat pump electrical input, 0.1 kW
    230: (33544, None),  # heat pump thermal output, 0.1 kW
    232: (33548, 100),  # PV2Heat power, 0.1 kW -> W
}
# Some plants (e.g. gas hybrids) leave these power registers at 0 while the portal has values.
POWER_CHANNELS = {229, 230, 232}


def format_version(raw: int | None) -> str | None:
    """32415 -> '3.24.15'."""
    if not raw:
        return None
    raw &= 0xFFFF
    return f"{raw // 10000}.{raw // 100 % 100:02d}.{raw % 100:02d}"


def runs(addresses: list[int], limit: int = 100) -> list[tuple[int, int]]:
    """Group sorted addresses into (start, count) blocks without gaps."""
    result: list[tuple[int, int]] = []
    for address in addresses:
        if result and address == sum(result[-1]) and result[-1][1] < limit:
            result[-1] = (result[-1][0], result[-1][1] + 1)
        else:
            result.append((address, 1))
    return result


def input_words(kind: str, value: float, unit: str | None) -> list[int]:
    """Register words for a value handed to the controller."""
    if kind == "temp":
        return [round(value * 10)]
    watts = max(0, round(value * 1000 if unit == "kW" else value))
    return [watts >> 16, watts & 0xFFFF]


def io_value(channel: Channel, inputs: dict[int, int]) -> Any:
    """Local value of a portal logging channel, or None if not available locally."""
    register = IO_REGISTERS.get(channel.id)
    if register is None or register[0] not in inputs:
        return None
    raw = inputs[register[0]]
    if register[1] is not None:
        return round(raw * register[1], 2)
    if 27 <= channel.id <= 40 and not channel.factor and raw > 0xFF and not raw & 0xFF:
        raw >>= 8  # most outputs carry their percentage in the high byte
    return channel.scale(raw)


@dataclass
class LocalData:
    """Raw registers of one poll and the decoded parameters."""

    inputs: dict[int, int] = field(default_factory=dict)
    params: dict[int, int] = field(default_factory=dict)
    model: ParameterModel | None = None

    @property
    def version(self) -> str | None:
        return format_version(self.inputs.get(REG_VERSION_SC))


class SolvisLocalCoordinator(DataUpdateCoordinator[LocalData]):
    """Polls the controller in the local network."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: ModbusClient, defs: Definitions) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} local", update_interval=LOCAL_INTERVAL)
        self.client = client
        self.defs = defs
        self._runs: list[tuple[int, int]] | None = None
        self._refused: set[str] = set()

    async def _probe(self) -> list[tuple[int, int]]:
        """Find the parameter registers this firmware answers (once, about 2 s)."""
        readable = []
        for address in sorted({r["group"] * 256 + r["index"] for r in self.defs.parameters}):
            try:
                await self.client.read(False, address)
            except ModbusError as err:
                if err.code is None:
                    raise
                continue
            readable.append(address)
        return runs(readable)

    async def _async_update_data(self) -> LocalData:
        data = LocalData()
        try:
            if self._runs is None:
                self._runs = await self._probe()
            await self._write_inputs()
            for start, count in INPUT_BLOCKS:
                try:
                    values = await self.client.read(True, start, count)
                except ModbusError as err:
                    if err.code is None:
                        raise
                    continue  # block not offered by this firmware
                data.inputs.update(zip(range(start, start + count), values, strict=True))
            for start, count in self._runs:
                values = await self.client.read(False, start, count)
                data.params.update(zip(range(start, start + count), values, strict=True))
        except ModbusError as err:
            raise UpdateFailed(str(err)) from err
        data.model = ParameterModel(self.defs, Version.parse(data.version))
        data.model.update([{"group": a >> 8, "index": a & 0xFF, "value": v} for a, v in data.params.items()])
        return data

    async def _write_inputs(self) -> None:
        """Hand the configured Home Assistant values to the controller."""
        options = self.config_entry.options
        if not options.get(CONF_ALLOW_WRITE, True):
            return
        for key, (address, kind) in INPUTS_TO_CONTROLLER.items():
            entity_id = options.get(key)
            state = self.hass.states.get(entity_id) if entity_id and key not in self._refused else None
            try:
                value = float(state.state) if state else None
            except ValueError:
                value = None  # unknown / unavailable
            if value is None:
                continue
            words = input_words(kind, value, state.attributes.get("unit_of_measurement"))
            try:
                # shortcut: two single writes (FC 6) for 32-bit values, as only FC 6 is
                # confirmed on the SC-3; use FC 16 if a torn value ever shows up.
                for offset, word in enumerate(words):
                    await self.client.write(address + offset, word)
            except ModbusError as err:
                if err.code is None:
                    raise
                self._refused.add(key)
                _LOGGER.warning("Controller refused %s (register %s): %s. Firmware or Modbus write access?",
                                key, address, err)

    async def async_write(self, address: int, raw: int) -> None:
        """Write a holding register and read back at once."""
        await self.client.write(address, raw)
        await self.async_refresh()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()
        self.client.close()
