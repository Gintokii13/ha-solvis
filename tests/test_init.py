"""Setup test with a simulated portal."""

from unittest.mock import AsyncMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.solvis.const import CONF_DEVICE_ID, CONF_DEVICE_LABEL, DOMAIN

DEVICE = "dev_test"
NOW = 1_800_000_000


def _io_row():
    values = [0] * 68
    values[0] = 442   # S1 44.2 °C
    values[9] = -7    # S10 outdoor -0.7 °C
    values[50] = 52   # heat pump thermal 5.2 kW
    values[60] = 14   # heat pump electric 1.4 kW
    values[63] = 1    # heating element stage
    return {"values": values, "timestamp": NOW - 60, "deviceVersion": "MA3.19.47", "extra": {"rh": False}}


def _sums_row():
    # Layout as transferred for firmware 3.19.x (16 counters).
    return {"data": [0, 0, 64, 0, 248, 0, 3136, 1754, 3153200, 0, 0, 215700, 6811, 6892, 25355300, 6766200], "timestamp": NOW - 300}



async def test_setup_and_write(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DEVICE,
        data={"email": "a@b.c", "password": "x", CONF_DEVICE_ID: DEVICE, CONF_DEVICE_LABEL: "Test"},
    )
    entry.add_to_hass(hass)
    client = "custom_components.solvis.SolvisPortalClient"
    with (
        patch(f"{client}.async_login", AsyncMock()),
        patch(f"{client}.get_parameters", AsyncMock(return_value={
            "deviceId": DEVICE, "deviceVersion": "MA3.19.47", "updatedAt": "2026-01-01T00:00:00Z",
            "parameterRows": [
                {"group": 0, "index": 0, "value": 5},
                {"group": 9, "index": 1, "value": 43},
                {"group": 11, "index": 2, "value": 2},
            ],
        })),
        patch(f"{client}.get_timeframes", AsyncMock(return_value={"list": [1, 2], "updatedAt": NOW})),
        patch(f"{client}.get_events", AsyncMock(return_value=[{"data": [12, 0, 0, 1], "id": "e1", "timestamp": NOW - 999}])),
        patch(f"{client}.get_io_data", AsyncMock(return_value=[_io_row()])),
        patch(f"{client}.get_sums", AsyncMock(return_value=[_sums_row()])),
        patch(f"{client}.get_signals", AsyncMock(return_value={"activeHeatSourceMode": [{"timestamp": "2026-01-01T00:00:00Z", "value": "normal"}]})),
        patch(f"{client}.set_parameters", AsyncMock(return_value="chg1")) as set_params,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        reg = er.async_get(hass)
        ents = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(reg, entry.entry_id)}

        heat = hass.states.get(ents[f"{DEVICE}_sum_heatEnergyElectricalHeatingElement"])
        assert heat.state == "215.7"
        assert heat.attributes["unit_of_measurement"] == "kWh"
        elec = hass.states.get(ents[f"{DEVICE}_sum_electricalEnergyHeatPump"])
        assert elec.state == "6766.2"
        s1 = hass.states.get(ents[f"{DEVICE}_io_temperatureBuffer"]) if f"{DEVICE}_io_temperatureBuffer" in ents else None
        outdoor = [k for k in ents if k.startswith(f"{DEVICE}_io_") and "utdoor" in k]
        assert outdoor, sorted(ents)
        assert hass.states.get(ents[outdoor[0]]).state == "-0.7"
        # Analog output next to the relay of the same pump gets its own name.
        names = {e.unique_id: e.original_name for e in er.async_entries_for_config_entry(reg, entry.entry_id)}
        assert names[f"{DEVICE}_io_loadPumpHeatPump_47"].endswith(" Drehzahl")
        assert not names[f"{DEVICE}_io_loadPumpHeatPump"].endswith(" Drehzahl")
        stage = hass.states.get(ents[f"{DEVICE}_running_heatingElementStage"])
        assert stage.state == "on"

        event = hass.states.get(ents[f"{DEVICE}_last_event"])
        assert event.state == "Meldung 12 (0/0)"
        assert event.attributes["active"] is True and event.attributes["count_24h"] == 1

        dhw = ents[f"{DEVICE}_set_dhwSetValue"]
        assert hass.states.get(dhw).state == "43.0"
        await hass.services.async_call("number", "set_value", {"entity_id": dhw, "value": 45}, blocking=True)
        set_params.assert_awaited_with(DEVICE, [("dhwSetValue", 45)])

        mode = ents[f"{DEVICE}_set_hc1Mode"]
        assert hass.states.get(mode).state == "Auto"
