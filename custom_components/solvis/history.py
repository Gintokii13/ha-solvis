"""Backfill long-term statistics of the counter sensors from the portal.

The portal keeps a counter snapshot at every local midnight. Each snapshot is
imported as one hourly statistics row that ends at that midnight, so daily
charts and the energy dashboard show the past days. Only the time before the
first row Home Assistant recorded itself is filled; existing rows are never
touched, and the imported sums are aligned to that first row so the series
stays continuous.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .definitions import Channel, counter_channels

_LOGGER = logging.getLogger(__name__)

_MIDNIGHT_TOLERANCE = 180  # seconds


@dataclass
class FirstRow:
    """First statistics row Home Assistant recorded for a sensor."""

    start: datetime
    state: float
    sum: float


def midnight_snapshots(rows: list[dict[str, Any]]) -> list[tuple[datetime, list[Any]]]:
    """Return the snapshot closest to each local midnight, oldest first."""
    found: dict[datetime, tuple[float, list[Any]]] = {}
    for row in rows:
        ts = row.get("timestamp")
        values = row.get("data")
        if ts is None or not values:
            continue
        moment = dt_util.as_local(dt_util.utc_from_timestamp(ts))
        midnight = dt_util.start_of_local_day(moment)
        nearest = midnight
        if (moment - midnight).total_seconds() > 12 * 3600:
            nearest = dt_util.start_of_local_day(moment + timedelta(days=1))
        distance = abs((moment - nearest).total_seconds())
        if distance <= _MIDNIGHT_TOLERANCE and (nearest not in found or distance < found[nearest][0]):
            found[nearest] = (distance, values)
    return [(midnight, values) for midnight, (_, values) in sorted(found.items())]


def build_rows(
    snapshots: list[tuple[datetime, list[Any]]],
    index: int,
    channel: Channel,
    first: FirstRow | None,
) -> list[dict[str, Any]]:
    """Statistics rows for one counter."""
    points: list[tuple[datetime, float]] = []
    for midnight, values in snapshots:
        if index >= len(values):
            continue
        raw = values[index]
        invalid = raw == 0xFFFFFFFF if channel.data_type == "uint32" else raw == 0xFFFF
        if raw is None or invalid:
            continue
        start = midnight - timedelta(hours=1)
        if first is not None and start >= first.start:
            continue
        points.append((start, float(channel.scale(raw))))
    if not points:
        return []
    if first is not None:
        offset = first.sum - first.state
    else:
        offset = -points[0][1]
    rows: list[dict[str, Any]] = []
    previous = None
    for start, state in points:
        if previous is not None and state < previous:
            # A counter never decreases; a lower value means a reset or a bad
            # snapshot, which would show up as negative energy.
            continue
        rows.append({"start": start, "state": state, "sum": round(state + offset, 6)})
        previous = state
    return rows


async def _first_row(hass: HomeAssistant, statistic_id: str, since: datetime) -> FirstRow | None:
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
        statistics_during_period,
    )

    result = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        since,
        None,
        {statistic_id},
        "hour",
        None,
        {"state", "sum"},
    )
    rows = result.get(statistic_id) or []
    for row in rows:
        if row.get("sum") is None or row.get("state") is None:
            continue
        start = row["start"]
        if not isinstance(start, datetime):
            start = dt_util.utc_from_timestamp(start)
        return FirstRow(start=start, state=float(row["state"]), sum=float(row["sum"]))
    return None


async def _metadata(hass: HomeAssistant, statistic_id: str) -> dict[str, Any] | None:
    from homeassistant.components.recorder import get_instance  # noqa: PLC0415
    from homeassistant.components.recorder.statistics import get_metadata  # noqa: PLC0415

    result = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={statistic_id})
    )
    item = result.get(statistic_id)
    return dict(item[1]) if item else None


async def async_import_history(hass: HomeAssistant, entry: Any, days: int) -> dict[str, int]:
    """Import up to ``days`` days of counter history. Returns rows per sensor."""
    from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
        async_import_statistics,
    )

    coordinator = entry.runtime_data.coordinator
    data = coordinator.data
    now = dt_util.now()
    since = dt_util.start_of_local_day(now - timedelta(days=days + 1))
    rows = await coordinator.client.get_sums(
        coordinator.device_id,
        int(since.timestamp()),
        int(now.timestamp()),
        str(dt_util.get_default_time_zone()),
        max_pages=200,
    )
    snapshots = midnight_snapshots(rows)
    if not snapshots:
        _LOGGER.warning("The portal returned no daily counter snapshots")
        return {}

    registry = er.async_get(hass)
    channels = counter_channels(coordinator.defs, data.version, coordinator.context(data))
    imported: dict[str, int] = {}
    for index, channel in enumerate(channels):
        unique_id = f"{coordinator.device_id}_sum_{channel.key}"
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, unique_id)
        if entity_id is None:
            continue
        metadata = await _metadata(hass, entity_id)
        if metadata is None or not metadata.get("has_sum"):
            # Nothing recorded yet (disabled sensor); the recorder creates the
            # metadata itself once the sensor reports.
            continue
        first = await _first_row(hass, entity_id, since - timedelta(days=1))
        stats = build_rows(snapshots, index, channel, first)
        if not stats:
            continue
        async_import_statistics(hass, metadata, stats)
        imported[entity_id] = len(stats)
    _LOGGER.info("Imported counter history: %s", imported)
    return imported
