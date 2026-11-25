"""The Solvis integration (SolvisPortal)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
import voluptuous as vol

from .api import SolvisAuthError, SolvisPortalClient, SolvisPortalError
from .const import CONF_DEVICE_ID, DOMAIN, PLATFORMS
from .coordinator import SolvisCoordinator
from .definitions import Definitions


@dataclass
class SolvisRuntimeData:
    """Runtime data of a config entry."""

    client: SolvisPortalClient
    coordinator: SolvisCoordinator
    defs: Definitions


type SolvisConfigEntry = ConfigEntry[SolvisRuntimeData]

_CARD_URL = "/solvis_static"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


SERVICE_IMPORT_HISTORY = "import_history"
_IMPORT_HISTORY_SCHEMA = vol.Schema(
    {vol.Optional("days", default=30): vol.All(vol.Coerce(int), vol.Range(min=1, max=365))}
)


async def _async_import_history(call: ServiceCall) -> ServiceResponse:
    """Backfill counter statistics of every loaded Solvis entry."""
    from .history import async_import_history  # noqa: PLC0415

    hass = call.hass
    if "recorder" not in hass.config.components:
        raise HomeAssistantError("The recorder is not running")
    result: dict[str, int] = {}
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        try:
            result.update(await async_import_history(hass, entry, call.data["days"]))
        except SolvisPortalError as err:
            raise HomeAssistantError(f"Portal request failed: {err}") from err
    return {"imported": result}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register services and serve the dashboard card shipped with the integration."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_IMPORT_HISTORY,
        _async_import_history,
        schema=_IMPORT_HISTORY_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    if getattr(hass, "http", None) is None:
        return True
    integration = await async_get_integration(hass, DOMAIN)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(_CARD_URL, str(Path(__file__).parent / "www"), cache_headers=False)]
    )
    if "frontend" in hass.config.components:
        add_extra_js_url(hass, f"{_CARD_URL}/solvis-schema-card.js?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SolvisConfigEntry) -> bool:
    """Set up Solvis from a config entry."""
    client = SolvisPortalClient(
        async_get_clientsession(hass), entry.data[CONF_EMAIL], entry.data[CONF_PASSWORD]
    )
    try:
        await client.async_login()
    except SolvisAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except SolvisPortalError as err:
        raise ConfigEntryNotReady(str(err)) from err

    defs = await hass.async_add_executor_job(Definitions.load)
    coordinator = SolvisCoordinator(hass, entry, client, entry.data[CONF_DEVICE_ID], defs)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = SolvisRuntimeData(client=client, coordinator=coordinator, defs=defs)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: SolvisConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: SolvisConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
