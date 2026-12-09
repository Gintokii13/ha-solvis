"""Local Modbus access: decoding, preference over the portal, writes."""

from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.solvis.const import CONF_DEVICE_ID, CONF_DEVICE_LABEL, CONF_HOST, DOMAIN
from custom_components.solvis.definitions import Channel
from custom_components.solvis.local import format_version, io_value, runs
from custom_components.solvis.modbus import ModbusError

from .test_init import DEVICE, NOW, _io_row, _sums_row


def test_helpers() -> None:
    assert format_version(32415) == "3.24.15"
    assert format_version(30100) == "3.01.00"
    assert runs([1, 2, 3, 7, 8, 10]) == [(1, 3), (7, 2), (10, 1)]
    assert runs(list(range(250))) == [(0, 100), (100, 100), (200, 50)]
    temp = Channel(9, "outdoorTemp", "S10", "°C", 0.1, 1, "temperature")
    assert io_value(temp, {33033: -7}) == -0.7
    pump = Channel(29, "pumpHc1", "A3", "%", None, 0, "output")
    assert io_value(pump, {33282: 25600}) == 100  # percentage in the high byte
    load = Channel(28, "loadPumpHeatPump", "A2", "%", 0.25, 0, "output")
    assert io_value(load, {33281: 400}) == 100
    pv = Channel(232, "pv2HeatPower", "PV-Pakt", "W", None, 0, "pv2Heat")
    assert io_value(pv, {33548: 12}) == 1200
    assert io_value(temp, {}) is None


class FakeModbus:
    """Controller answering a fixed register set."""

    def __init__(self, *_args) -> None:
        self.holding = {0: 5, 2: 1, 2305: 43, 2322: 0, 2817: 1, 2818: 0x0102, 2826: 100}
        self.inputs = {32770: 32415, 32771: 30100, 33033: 95, 33045: 0, 33792: 2}
        self.writes: list[tuple[int, int]] = []
        self.refuse: set[int] = set()

    async def read(self, input_registers: bool, address: int, count: int = 1) -> list[int]:
        table = self.inputs if input_registers else self.holding
        span = range(address, address + count)
        if not all(a in table for a in span):
            if input_registers and any(a in table for a in span):
                return [table.get(a, 0) for a in span]
            raise ModbusError("illegal address", 2)
        return [table[a] for a in span]

    async def write(self, address: int, value: int) -> None:
        if address in self.refuse:
            raise ModbusError("illegal address", 2)
        self.writes.append((address, value))
        self.holding[address] = value

    def close(self) -> None:
        pass


async def test_local_values_and_writes(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DEVICE,
        data={"email": "a@b.c", "password": "x", CONF_DEVICE_ID: DEVICE, CONF_DEVICE_LABEL: "Test"},
        options={CONF_HOST: "192.0.2.1", "port": 502},
    )
    entry.add_to_hass(hass)
    fake = FakeModbus()
    client = "custom_components.solvis.SolvisPortalClient"
    with (
        patch("custom_components.solvis.ModbusClient", lambda *a: fake),
        patch(f"{client}.async_login", AsyncMock()),
        patch(f"{client}.get_parameters", AsyncMock(return_value={
            "deviceVersion": "MA3.24.15",
            "parameterRows": [{"group": 9, "index": 1, "value": 40}, {"group": 11, "index": 2, "value": 2}],
        })),
        patch(f"{client}.get_timeframes", AsyncMock(return_value={"list": [], "updatedAt": NOW})),
        patch(f"{client}.get_events", AsyncMock(return_value=[])),
        patch(f"{client}.get_io_data", AsyncMock(return_value=[_io_row()])),
        patch(f"{client}.get_sums", AsyncMock(return_value=[_sums_row()])),
        patch(f"{client}.get_signals", AsyncMock(return_value={})),
        patch(f"{client}.set_parameters", AsyncMock(return_value="chg1")) as set_params,
        patch(f"{client}.activate_reheating", AsyncMock()) as portal_reheat,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        reg = er.async_get(hass)
        ents = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}

        # Local register wins over the portal row (-0.7 °C there).
        outdoor = next(k for k in ents if k.startswith(f"{DEVICE}_io_") and "utdoor" in k)
        assert hass.states.get(ents[outdoor]).state == "9.5"
        assert hass.states.get(ents[f"{DEVICE}_local_firmware_sc"]).state == "3.24.15"
        assert hass.states.get(ents[f"{DEVICE}_local_messages"]).state == "2"
        assert hass.states.get(ents[f"{DEVICE}_local_digin_error"]).state == "off"

        # Parameters come from the controller (43, the portal says 40).
        dhw = ents[f"{DEVICE}_set_dhwSetValue"]
        assert hass.states.get(dhw).state == "43.0"
        await hass.services.async_call("number", "set_value", {"entity_id": dhw, "value": 45}, blocking=True)
        assert fake.writes[-1] == (2305, 45)
        set_params.assert_not_awaited()

        # Installer setting with factor, only offered locally.
        slope = ents[f"{DEVICE}_set_hkr1_steilheit"]
        assert hass.states.get(slope).state == "1.0"
        await hass.services.async_call("number", "set_value", {"entity_id": slope, "value": 1.2}, blocking=True)
        assert fake.writes[-1] == (2826, 120)

        # Masked enum: bits outside the mask stay untouched.
        mode = ents[f"{DEVICE}_set_hc1Mode"]
        assert hass.states.get(mode).state == "Auto"
        await hass.services.async_call("select", "select_option", {"entity_id": mode, "option": "Eco"}, blocking=True)
        assert fake.writes[-1] == (2818, 0x0106)

        # Refused locally -> portal, where the portal allows the change.
        fake.refuse.add(2305)
        await hass.services.async_call("number", "set_value", {"entity_id": dhw, "value": 50}, blocking=True)
        set_params.assert_awaited_with(DEVICE, [("dhwSetValue", 50)])

        switch = ents[f"{DEVICE}_local_reheat"]
        assert hass.states.get(switch).state == "off"
        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
        assert fake.writes[-1] == (2322, 1)
        assert hass.states.get(switch).state == "on"
        await hass.services.async_call("button", "press", {"entity_id": ents[f"{DEVICE}_reheat"]}, blocking=True)
        portal_reheat.assert_not_awaited()
