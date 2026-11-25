"""Backfill of counter statistics from the portal's daily snapshots."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.solvis.const import CONF_DEVICE_ID, CONF_DEVICE_LABEL, DOMAIN

from .test_init import DEVICE, _io_row, _sums_row

@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Start the recorder before Home Assistant is set up."""
    yield


HEATER_INDEX = 11  # position of the heating element counter (Wh)


def _snapshot(ts: float, heater_wh: int) -> dict:
    data = list(_sums_row()["data"])
    data[HEATER_INDEX] = heater_wh
    return {"data": data, "timestamp": int(ts)}


async def test_import_history(recorder_mock, hass: HomeAssistant) -> None:
    today = dt_util.start_of_local_day()
    days = [today - timedelta(days=n) for n in (3, 2, 1, 0)]
    snapshots = [
        _snapshot(day.timestamp() + 30, wh)
        for day, wh in zip(days, (200_000, 205_000, 210_000, 213_000), strict=True)
    ]
    # A lower value (bad snapshot) must be skipped rather than imported.
    snapshots.insert(1, _snapshot((days[0] + timedelta(days=0, hours=24, seconds=-60)).timestamp(), 1_000))
    current = _snapshot(dt_util.utcnow().timestamp(), 215_700)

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
            "parameterRows": [{"group": 0, "index": 0, "value": 5}],
        })),
        patch(f"{client}.get_timeframes", AsyncMock(return_value={"list": [], "updatedAt": 0})),
        patch(f"{client}.get_events", AsyncMock(return_value=[])),
        patch(f"{client}.get_io_data", AsyncMock(return_value=[_io_row()])),
        patch(f"{client}.get_sums", AsyncMock(return_value=[*snapshots, current])),
        patch(f"{client}.get_signals", AsyncMock(return_value={})),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        reg = er.async_get(hass)
        heater = reg.async_get_entity_id("sensor", DOMAIN, f"{DEVICE}_sum_heatEnergyElectricalHeatingElement")
        assert heater

        # What Home Assistant recorded itself: first row at 10:00 today.
        first_start = today + timedelta(hours=10)
        async_import_statistics(
            hass,
            {
                "has_mean": False,
                "mean_type": StatisticMeanType.NONE,
                "has_sum": True,
                "name": None,
                "source": "recorder",
                "statistic_id": heater,
                "unit_class": "energy",
                "unit_of_measurement": "kWh",
            },
            [{"start": first_start, "state": 215.7, "sum": 0.0}],
        )
        await async_wait_recording_done(hass)

        response = await hass.services.async_call(
            DOMAIN, "import_history", {"days": 5}, blocking=True, return_response=True
        )
        await async_wait_recording_done(hass)

    assert response["imported"][heater] == 4

    stats = await hass.async_add_executor_job(
        statistics_during_period,
        hass,
        today - timedelta(days=5),
        None,
        {heater},
        "hour",
        None,
        {"state", "sum"},
    )
    rows = [(dt_util.utc_from_timestamp(r["start"]), r["state"], round(r["sum"], 3)) for r in stats[heater]]
    assert rows == [
        (dt_util.as_utc(days[0] - timedelta(hours=1)), 200.0, -15.7),
        (dt_util.as_utc(days[1] - timedelta(hours=1)), 205.0, -10.7),
        (dt_util.as_utc(days[2] - timedelta(hours=1)), 210.0, -5.7),
        (dt_util.as_utc(days[3] - timedelta(hours=1)), 213.0, -2.7),
        (dt_util.as_utc(first_start), 215.7, 0.0),
    ]
