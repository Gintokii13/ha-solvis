"""Local Modbus access: decoding, preference over the portal, writes."""

from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.solvis.const import CONF_DEVICE_ID, CONF_DEVICE_LABEL, CONF_HOST, DOMAIN
from custom_components.solvis.definitions import Channel
from custom_components.solvis.local import format_version, input_words, io_value, runs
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
    assert input_words("temp", -1.25, "°C") == [-12]
    assert input_words("power", 70.5, "kW") == [1, 4964]  # 70500 W
    assert input_words("power", -300, "W") == [0, 0]


class FakeModbus:
    """Controller answering a fixed register set."""

    def __init__(self, *_args) -> None:
        self.holding = {0: 5, 2: 1, 2305: 43, 2322: 0, 2817: 1, 2818: 0x0102, 2826: 100}
        self.inputs = {32770: 32415, 32771: 30100, 33033: 95, 33045: 0, 33792: 2}
        self.inputs.update({34316: 352, 34317: 301, 34318: 51, 34319: 120, 34320: 36})  # newer firmware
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
        options={
            CONF_HOST: "192.0.2.1",
            "port": 502,
            "room_1": "sensor.room",
            "room_2": "sensor.room_2",
            "em_power_to_use": "sensor.surplus",
        },
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.room", "21.4", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.room_2", "20.0", {"unit_of_measurement": "°C"})
    hass.states.async_set("sensor.surplus", "1.5", {"unit_of_measurement": "kW"})
    fake = FakeModbus()
    fake.refuse.add(34305)  # firmware without this register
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

        # Newer firmware: heating circuit values read, Home Assistant values handed over.
        assert hass.states.get(ents[f"{DEVICE}_local_hc_flow"]).state == "35.2"
        assert hass.states.get(ents[f"{DEVICE}_local_hc_power"]).state == "3.6"
        assert f"{DEVICE}_local_em_status" not in ents
        assert (34304, 214) in fake.writes
        assert (34560, 0) in fake.writes and (34561, 1500) in fake.writes
        sent = len([w for w in fake.writes if w[0] == 34304])
        await entry.runtime_data.coordinator.local.async_refresh()
        assert len([w for w in fake.writes if w[0] == 34304]) == sent + 1  # sent every poll

        # Parameters come from the controller (43, the portal says 40).
        dhw = ents[f"{DEVICE}_set_dhwSetValue"]
        assert hass.states.get(dhw).state == "43.0"
        await hass.services.async_call("number", "set_value", {"entity_id": dhw, "value": 45}, blocking=True)
        assert (2305, 45) in fake.writes
        set_params.assert_not_awaited()

        # Installer setting with factor, only offered locally.
        slope = ents[f"{DEVICE}_set_hkr1_steilheit"]
        assert hass.states.get(slope).state == "1.0"
        await hass.services.async_call("number", "set_value", {"entity_id": slope, "value": 1.2}, blocking=True)
        assert (2826, 120) in fake.writes

        # Masked enum: bits outside the mask stay untouched.
        mode = ents[f"{DEVICE}_set_hc1Mode"]
        assert hass.states.get(mode).state == "Auto"
        await hass.services.async_call("select", "select_option", {"entity_id": mode, "option": "Eco"}, blocking=True)
        assert (2818, 0x0106) in fake.writes

        # Refused locally -> portal, where the portal allows the change.
        fake.refuse.add(2305)
        await hass.services.async_call("number", "set_value", {"entity_id": dhw, "value": 50}, blocking=True)
        set_params.assert_awaited_with(DEVICE, [("dhwSetValue", 50)])

        switch = ents[f"{DEVICE}_local_reheat"]
        assert hass.states.get(switch).state == "off"
        await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
        assert (2322, 1) in fake.writes
        assert hass.states.get(switch).state == "on"
        await hass.services.async_call("button", "press", {"entity_id": ents[f"{DEVICE}_reheat"]}, blocking=True)
        portal_reheat.assert_not_awaited()


async def test_options_inputs_step(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DEVICE, data={CONF_DEVICE_ID: DEVICE}, options={"room_1": "sensor.a"}
    )
    entry.add_to_hass(hass)
    with patch("custom_components.solvis.config_flow._check_modbus", AsyncMock(return_value=None)):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"allow_write": True, CONF_HOST: "192.0.2.1", "port": 502}
        )
        assert result["step_id"] == "inputs"
        result = await hass.config_entries.options.async_configure(result["flow_id"], {"em_power_to_use": "sensor.b"})
    # Fields left empty are removed, so a cleared sensor stops being sent.
    assert entry.options == {"allow_write": True, CONF_HOST: "192.0.2.1", "port": 502, "em_power_to_use": "sensor.b"}


async def test_setup_flow_asks_for_local_access(hass: HomeAssistant) -> None:
    flow = "custom_components.solvis.config_flow"
    devices = [{"deviceId": DEVICE, "deviceLabel": "Anlage"}]
    local = {CONF_HOST: "192.0.2.1", "port": 502}
    with (
        patch(f"{flow}.SolvisPortalClient.async_login", AsyncMock()),
        patch(f"{flow}.SolvisPortalClient.get_owned_devices", AsyncMock(return_value=devices)),
        patch(f"{flow}._check_modbus", AsyncMock(side_effect=["modbus_unreachable", None])),
        patch("custom_components.solvis.async_setup_entry", AsyncMock(return_value=True)),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"email": "a@b.c", "password": "x"})
        assert result["step_id"] == "local"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], local)
        assert result["errors"] == {CONF_HOST: "modbus_unreachable"}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], local)
    assert result["type"] == "create_entry"
    assert result["options"] == {CONF_HOST: "192.0.2.1", "port": 502}


def test_power_register_not_fed_uses_portal() -> None:
    from types import SimpleNamespace

    from custom_components.solvis.coordinator import SolvisCoordinator

    hp = Channel(230, "hpPower", "Therm. Leistung WP", "kW", 0.1, 1, None)
    fake = SimpleNamespace(
        data=SimpleNamespace(io_values={"hpPower": (hp, 3.2)}),
        local_ok=True,
        local=SimpleNamespace(data=SimpleNamespace(inputs={33544: 0})),
    )
    assert SolvisCoordinator.io_item(fake, "hpPower") == (hp, 3.2)  # register 0, portal 3.2
    fake.local.data.inputs[33544] = 35
    assert SolvisCoordinator.io_item(fake, "hpPower") == (hp, 3.5)  # register fed: local wins
