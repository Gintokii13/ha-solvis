"""Device model of SolvisControl 3 as used by the SolvisPortal.

The portal transfers logging rows, counters and parameters as plain integer
lists. The meaning of each position is defined by the portal web client; the
relevant parts of that model are shipped in ``model/*.json``. This module
turns the raw lists into named, scaled values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
import re
from typing import Any

_LOGGER = logging.getLogger(__name__)

_DEF_DIR = Path(__file__).parent / "model"

VERSION_TYPE_MA = 0
_VERSION_RE = re.compile(r"^(\w{2})(?:(\d+)\.)?(?:(\d+)\.)?(\*|\d+)$")


@dataclass(frozen=True, order=True)
class Version:
    """Controller firmware version (e.g. ``MA3.19.47``)."""

    major: int
    minor: int
    patch: int
    type: int = VERSION_TYPE_MA

    @classmethod
    def parse(cls, value: str | None) -> Version | None:
        """Parse a portal version string; returns None if unknown."""
        if not value:
            return None
        value = value.strip()
        match = _VERSION_RE.match(value)
        if match:
            nums = [int(x) if x and x != "*" else 0 for x in match.groups()[1:]]
            return cls(nums[0], nums[1], nums[2])
        nums = [int(x) for x in re.findall(r"\d+", value)[:3]]
        if not nums:
            return None
        while len(nums) < 3:
            nums.append(0)
        return cls(*nums)

    def compare(self, other: str) -> int:
        """Compare with a version spec like ``3.2.x``; x counts as 0."""
        parts = [0 if p in ("x", "*", "") else int(p) for p in other.split(".")]
        while len(parts) < 3:
            parts.append(0)
        mine = (self.major, self.minor, self.patch)
        theirs = tuple(parts[:3])
        return (mine > theirs) - (mine < theirs)

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


# Event codes with a fixed text (portal web client, firmware 3.x).
_EVENT_TEXT_KEYS: dict[int, str] = {
    3: "fuseNbg", 4: "overTemperature", 5: "deltaTSolar", 6: "solarBufferFull",
    9: "systemPressure", 10: "condensate", 20: "solarPressure", 21: "noVoltageAtSt1",
    31: "hpMiaVolumetricFlowSensor", 37: "fillModeIws", 38: "gasBubbles", 39: "hpManualOff",
    40: "hpLocked", 41: "electricHeatingElement", 42: "wpAlsonic", 43: "hkAlsonic",
    44: "lowPressureNotification", 45: "lowPressureError", 46: "leakage", 47: "hotGas",
    48: "pressureSensor", 49: "electricHeatingElement", 51: "blockingTime",
    58: "highPressureSensorError", 61: "lowPressureSensorNotification", 62: "lowPressureSensorError",
    63: "defrostNotification", 64: "defrostError", 65: "defrostInfo",
    67: "overheatingNotification", 68: "overheatingError",
    71: "volumetricFlowNotification", 72: "volumetricFlowError", 73: "connectionHp",
    76: "rotarySwitch", 78: "missingIwsParameters",
}

# PV2Heat (code 27): bit field up to firmware 3.21.8, error number afterwards.
_PV2HEAT_BITS_OLD: dict[int, str] = {1: "pv2heat0x1", 2: "pv2heat0x2", 4: "pv2heat0x4"}
_PV2HEAT_NEW: dict[int, Any] = {
    1: "pv2HeatMstbTriggered", 2: "pv2HeatPowerMeterTampered", 4: "pv2HeatNoConnection",
    10: {1: "pv2HeatT1Disconnected", 2: "pv2HeatT1ShortCircuit"},
    11: {1: "pv2HeatT2Disconnected", 2: "pv2HeatT2ShortCircuit"},
    12: {1: "pv2HeatT3Disconnected", 2: "pv2HeatT3ShortCircuit"},
    13: {1: "pv2HeatT4Disconnected", 2: "pv2HeatT4ShortCircuit"},
    14: "pv2HeatMstbTriggered", 15: "pv2HeatStbBridgeRemoved", 16: "pv2HeatOvertempHeatingElement",
    17: "pv2HeatEmergencyOperation", 18: "pv2HeatReleaseBridgeRemoved", 19: "pv2HeatPowerMeterTampered",
}

# Event type, 4th entry of an event (portal: activated/deactivated/acknowledged/unlocked).
EVENT_ACTIVATED = 1


def _load(name: str) -> Any:
    with (_DEF_DIR / name).open(encoding="utf-8") as handle:
        return json.load(handle)


@dataclass
class Definitions:
    """Loaded definition files."""

    io: dict[str, list[dict[str, Any]]]
    parameters: list[dict[str, Any]]
    labels: dict[str, dict[str, str]]

    @classmethod
    def load(cls) -> Definitions:
        """Load from disk (blocking, run in executor)."""
        return cls(
            io=_load("io.json"),
            parameters=_load("parameters.json"),
            labels=_load("labels_de.json"),
        )

    def io_label(self, io_use: str | None, fallback: str) -> str:
        """German label of an io use key."""
        if io_use and io_use in self.labels.get("IoUse", {}):
            return self.labels["IoUse"][io_use]
        return fallback

    def parameter_label(self, label_key: str | None, fallback: str) -> str:
        """German label of a parameter."""
        if label_key and label_key in self.labels.get("parameterLabel", {}):
            return self.labels["parameterLabel"][label_key]
        return fallback

    def enum_label(self, enum_type: str) -> str:
        """German label of an enum value."""
        return self.labels.get("parameterEnumValue", {}).get(enum_type, enum_type)

    def event_text(self, key: str) -> str | None:
        """German text of a device event key."""
        return self.labels.get("DeviceEventTexts", {}).get(key)

    def describe_event(self, data: list[int], version: Version | None) -> str:
        """German text of a raw event entry ``[code, para1, para2, type]``.

        Follows the portal web client for firmware 3.x. shortcut: codes with
        parameter-dependent texts (heat source, heat pump, sensor check ...)
        fall back to the raw numbers; port their handlers when one shows up.
        """
        code, para1, para2 = (list(data) + [None, None, None])[:3]
        if code == 0:
            return self._restart_text(para1 or 0, para2 or 0, version)
        if code == 27:
            if version is not None and version.compare("3.21.8") <= 0:
                key = _PV2HEAT_BITS_OLD.get(para1)
            else:
                key = _PV2HEAT_NEW.get(para1)
                if isinstance(key, dict):
                    key = key.get(para2)
            text = self.event_text(key) if key else None
            return f"{self.event_text('pv2heatPrefix')} {text or f'({para1}/{para2})'}"
        key = _EVENT_TEXT_KEYS.get(code)
        text = self.event_text(key) if key else None
        return text or f"Meldung {code} ({para1}/{para2})"

    def _restart_text(self, para1: int, para2: int, version: Version | None) -> str:
        reason = {0: "restartReasonSoftware", 1: "restartReasonPower", 2: "restartReasonPower", 128: "restartReasonWatchdog"}
        parts = [self.event_text(reason[para1 >> 4]) or ""] if (para1 >> 4) in reason else ["Neustart."]
        if para1 & 15 == 3:
            parts.append(self.event_text("restartDowngrade") or "")
        elif para1 & 15 == 4:
            old = f"{para2 // 10000}.{para2 % 10000 // 100}.{para2 % 100}" if 0 < para2 // 10000 <= 50 else None
            text = self.event_text("restartUpdate1") or ""
            if old:
                text += f"{self.event_text('restartUpdate2')}{old}"
            if version is not None:
                text += f"{self.event_text('restartUpdate3')}{version}"
            parts.append(text + ".")
        return " ".join(p for p in parts if p)

    def special_value_label(self, key: str) -> str:
        """Label for special logging values (open/short circuit ...)."""
        short = key.rsplit(".", 1)[-1]
        return self.labels.get("LoggingSpecialValueLabels", {}).get(short, short)


# ---------------------------------------------------------------------------
# Parameters
# ---------------------------------------------------------------------------


@dataclass
class ParameterValue:
    """A decoded control parameter."""

    id: str
    group: int
    index: int
    raw: int
    value: float | int | str | None
    type: dict[str, Any]
    ui: dict[str, Any]


def _trailing_zeros(mask: int) -> int:
    shift = 0
    while mask and not mask & 1:
        mask >>= 1
        shift += 1
    return shift


def _apply_mapping(raw: int, type_def: dict[str, Any]) -> int:
    mapping = type_def.get("mapping")
    if mapping and mapping.get("type") == "masked":
        mask = int(mapping["mask"])
        if type_def.get("class") == "enum":
            return raw & mask
        return (raw & mask) >> _trailing_zeros(mask)
    return raw


def decode_value(raw: int, type_def: dict[str, Any]) -> float | int | str | None:
    """Decode a raw row value according to a parameter type."""
    cls = type_def.get("class")
    value = _apply_mapping(raw, type_def)
    if cls == "enum":
        for option in type_def.get("values", []):
            if option.get("value") == value:
                return option.get("type")
        return None
    if cls == "range":
        if (
            not type_def.get("mapping")
            and type_def.get("min") is not None
            and type_def["min"] < 0
            and value >= 0x8000
        ):
            value -= 0x10000
        factor = type_def.get("factor")
        if factor:
            decimals = type_def.get("decimalPlaces", 2)
            return round(value * factor, decimals)
        return value
    if cls == "15minStep":
        return value
    return None


def _version_ok(entry: dict[str, Any], version: Version | None) -> bool:
    if version is None:
        return True
    if entry.get("minVersion") and version.compare(entry["minVersion"]) < 0:
        return False
    if entry.get("maxVersion") and version.compare(entry["maxVersion"]) > 0:
        return False
    return True


class ParameterModel:
    """Decodes parameter rows of one device."""

    def __init__(self, defs: Definitions, version: Version | None) -> None:
        self._defs = defs
        self.version = version
        self.values: dict[str, ParameterValue] = {}

    def update(self, rows: list[dict[str, Any]]) -> None:
        """Decode the raw parameter rows from the portal."""
        raw_rows = {(r["group"], r["index"]): int(r["value"]) for r in rows}
        # Pass 1: base types (needed to evaluate conditions in pass 2).
        context: dict[str, Any] = {}
        resolved: list[tuple[dict[str, Any], dict[str, Any], int, int, int]] = []
        for row in self._defs.parameters:
            key = (row["group"], row["index"])
            if key not in raw_rows:
                continue
            for param in row["parameters"]:
                if not _version_ok(param, self.version):
                    continue
                type_def = param["type"]
                for variant in param.get("valuesOn", []):
                    if "condition" in variant:
                        continue
                    if _version_ok(variant, self.version):
                        type_def = {**type_def, **variant["set"].get("type", {})}
                resolved.append((param, type_def, row["group"], row["index"], raw_rows[key]))
                context[param["id"]] = decode_value(raw_rows[key], type_def)
        # Pass 2: condition-dependent types.
        values: dict[str, ParameterValue] = {}
        for param, type_def, group, index, raw in resolved:
            for variant in param.get("valuesOn", []):
                cond = variant.get("condition")
                if cond is not None and evaluate_condition(cond, context):
                    type_def = {**type_def, **variant["set"].get("type", {})}
            if type_def.get("class") == "constant":
                continue
            values[param["id"]] = ParameterValue(
                id=param["id"],
                group=group,
                index=index,
                raw=raw,
                value=decode_value(raw, type_def),
                type=type_def,
                ui=param.get("ui", {}),
            )
        self.values = values

    def context(self) -> dict[str, Any]:
        """Decoded values by id, used to evaluate model conditions."""
        return {key: item.value for key, item in self.values.items()}


# ---------------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------------


def _named_condition(name: str, ctx: dict[str, Any]) -> bool:
    system = ctx.get("systemType")
    if name == "hasHp":
        return system == "hp" or ctx.get("hpHybrid") == "hpHybrid"
    if name == "hasHc1":
        return True
    if name in ("hasHc2", "hasHc3"):
        mode = ctx.get(f"hc{name[-1]}Mode")
        return mode not in (None, "off")
    return False


def evaluate_condition(cond: Any, ctx: dict[str, Any]) -> bool:
    """Evaluate a portal model condition against decoded parameter values."""
    if cond is None:
        return True
    if isinstance(cond, str):
        return _named_condition(cond, ctx)
    if isinstance(cond, list):
        return all(evaluate_condition(c, ctx) for c in cond)
    if not isinstance(cond, dict):
        return False
    for key, expected in cond.items():
        if key == "or":
            if not any(evaluate_condition(c, ctx) for c in expected):
                return False
        elif key == "and":
            if not all(evaluate_condition(c, ctx) for c in expected):
                return False
        elif key == "not":
            if evaluate_condition(expected, ctx):
                return False
        else:
            actual = ctx.get(key)
            options = expected if isinstance(expected, list) else [expected]
            if actual not in options:
                return False
    return True


# ---------------------------------------------------------------------------
# Logging columns and counters
# ---------------------------------------------------------------------------


@dataclass
class Channel:
    """One logging column or counter."""

    id: int
    key: str
    name: str
    unit: str | None
    factor: float | None
    decimals: int
    io_group: str | None
    data_type: str | None = None
    unit_type: int | None = None
    special_values: dict[str, str] = field(default_factory=dict)

    def scale(self, raw: int | None) -> float | int | None:
        """Scale a raw value."""
        if raw is None:
            return None
        if self.data_type != "uint32" and raw >= 0x8000 and self.unit == "°C":
            raw -= 0x10000
        if self.factor:
            factor_digits = len(f"{self.factor:.10f}".rstrip("0").split(".")[1])
            return round(raw * self.factor, max(self.decimals, factor_digits))
        return raw


def _entry_ok(entry: dict[str, Any], version: Version | None) -> bool:
    if version is None:
        return True
    if entry.get("versionTypes") is not None and version.type not in entry["versionTypes"]:
        return False
    if entry.get("minZrVersion") and version.compare(entry["minZrVersion"]) < 0:
        return False
    if entry.get("maxZrVersion") and version.compare(entry["maxZrVersion"]) > 0:
        return False
    return True


def _resolve_meta(entry: dict[str, Any], version: Version | None, ctx: dict[str, Any]) -> dict[str, Any]:
    meta = dict(entry.get("meta") or {})
    for overwrite in entry.get("metaOverwrite") or []:
        conds = overwrite.get("metaConds")
        if conds is None:
            meta.update(overwrite["meta"])
            break
        for mc in conds:
            version_ok = True
            if mc.get("version") and version is not None:
                vc = mc["version"]
                if vc.get("versionType") is not None and version.type not in vc["versionType"]:
                    version_ok = False
                if vc.get("minVersion") and version.compare(vc["minVersion"]) < 0:
                    version_ok = False
                if vc.get("maxVersion") and version.compare(vc["maxVersion"]) > 0:
                    version_ok = False
            if version_ok and evaluate_condition(mc.get("conds"), ctx):
                meta.update(overwrite["meta"])
                return meta
    return meta


def _make_channel(defs: Definitions, entry: dict[str, Any], version: Version | None, ctx: dict[str, Any]) -> Channel:
    meta = _resolve_meta(entry, version, ctx)
    io_use = meta.get("ioUse")
    name = defs.io_label(io_use, entry.get("name") or str(entry["id"]))
    special = {}
    for raw_key, label in (entry.get("specialValues") or {}).items():
        # "off"/"on" of relay outputs are regular values, not sensor faults.
        if label.rsplit(".", 1)[-1] in ("off", "on"):
            continue
        special[raw_key] = defs.special_value_label(label)
    return Channel(
        id=entry["id"],
        key=io_use or f"io_{entry['id']}",
        name=name,
        unit=entry.get("unit"),
        factor=entry.get("factor"),
        decimals=entry.get("decimalPlaces", 0),
        io_group=entry.get("ioGroup"),
        data_type=meta.get("dataType"),
        unit_type=entry.get("unitType"),
        special_values=special,
    )


def logging_columns(
    defs: Definitions, version: Version | None, ctx: dict[str, Any], expected_len: int | None = None
) -> list[Channel | None]:
    """Return the channel for each column of a logging row (None = hidden)."""

    def build(local_ctx: dict[str, Any]) -> list[Channel | None]:
        cols: list[Channel | None] = []
        for entry in defs.io["minutes"]:
            if not _entry_ok(entry, version):
                continue
            if entry.get("conds") is not None and not evaluate_condition(entry["conds"], local_ctx):
                continue
            if entry.get("ioGroup") == "manualModes":
                cols.append(None)
                continue
            cols.append(_make_channel(defs, entry, version, local_ctx))
        return cols

    columns = build(ctx)
    if expected_len is None or len(columns) == expected_len:
        return columns
    # Parameters may not be known yet; try the two common system families.
    for guess in ({**ctx, "systemType": "hp"}, {**ctx, "systemType": "sx", "sxType": "sxBus"}, {**ctx, "systemType": "sl"}):
        candidate = build(guess)
        if len(candidate) == expected_len:
            _LOGGER.debug("Logging columns matched with assumed context %s", guess)
            return candidate
    if expected_len > len(columns):
        # Newer firmware appends columns; the portal maps by position and ignores them too.
        _LOGGER.debug(
            "Logging row has %s values, the model knows %s; trailing values ignored", expected_len, len(columns)
        )
    else:
        _LOGGER.warning(
            "Logging row has %s values but the model defines %s columns; values may be misassigned",
            expected_len,
            len(columns),
        )
    return columns


def counter_channels(defs: Definitions, version: Version | None, ctx: dict[str, Any]) -> list[Channel]:
    """Counters in the order the portal transfers them.

    The portal only transfers counters that exist for the controller firmware,
    so entries outside the version range are skipped before positions are
    assigned.
    """
    return [
        _make_channel(defs, entry, version, ctx)
        for entry in defs.io["sums"]
        if _entry_ok(entry, version)
        and (entry.get("conds") is None or evaluate_condition(entry["conds"], ctx))
    ]
