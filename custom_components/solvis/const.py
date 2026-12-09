"""Constants for the Solvis integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "solvis"

CONF_DEVICE_ID: Final = "device_id"
CONF_DEVICE_LABEL: Final = "device_label"
CONF_ALLOW_WRITE: Final = "allow_write"
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
DEFAULT_PORT: Final = 502

# Public configuration of the SolvisPortal web client.
PORTAL_BASE_URL: Final = "https://solvisportal.de"
AWS_REGION: Final = "eu-central-1"
USER_POOL_ID: Final = "eu-central-1_Q5N3qkUDh"
USER_POOL_CLIENT_ID: Final = "6vcn17avmu51a899tk5luh4otj"
IDENTITY_POOL_ID: Final = "eu-central-1:0e407e2e-d125-44eb-884a-5138fdfe5f1a"
SIGNING_SERVICE: Final = "execute-api"

FAST_INTERVAL: Final = timedelta(minutes=2)
SLOW_INTERVAL: Final = timedelta(minutes=30)
LOCAL_INTERVAL: Final = timedelta(seconds=15)

# How far back to look for the most recent logging row / counter row.
IO_LOOKBACK_SECONDS: Final = 30 * 60
SUMS_LOOKBACK_SECONDS: Final = 3 * 24 * 3600
EVENTS_LOOKBACK_SECONDS: Final = 14 * 24 * 3600

# Parameter access levels as used by the portal. Only parameters of the
# end-user level are offered for writing.
WRITABLE_USER_LEVELS: Final = frozenset({"expert"})

# Parameters that are enabled by default as controls.
DEFAULT_ENABLED_PARAMETERS: Final = frozenset(
    {
        "dhwSetValue",
        "hc1Mode",
        "hc2Mode",
        "hc3Mode",
    }
)

# Heating circuit 1 settings (writable over Modbus) that are enabled by default.
DEFAULT_ENABLED_PREFIXES: Final = (
    "hkr1_ww_vorrang",
    "hkr1_fix_",
    "hkr1_kurve_",
    "hkr1_steilheit",
)

PLATFORMS: Final = ["binary_sensor", "button", "number", "select", "sensor", "switch"]
