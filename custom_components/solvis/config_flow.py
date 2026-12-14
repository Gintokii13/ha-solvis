"""Config flow for Solvis."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SolvisAuthError, SolvisMfaRequired, SolvisPortalClient, SolvisPortalError
from .const import (
    CONF_ALLOW_WRITE,
    CONF_DEVICE_ID,
    CONF_DEVICE_LABEL,
    CONF_HOST,
    CONF_PORT,
    DEFAULT_PORT,
    DOMAIN,
)
from .local import INPUTS_TO_CONTROLLER
from .modbus import ModbusClient, ModbusError

_LOGGER = logging.getLogger(__name__)

_USER_SCHEMA = vol.Schema({vol.Required(CONF_EMAIL): str, vol.Required(CONF_PASSWORD): str})


def _device_id(device: dict[str, Any]) -> str | None:
    return device.get("deviceId") or device.get("id")


def _device_label(device: dict[str, Any]) -> str:
    return device.get("deviceLabel") or device.get("label") or device.get("name") or _device_id(device) or "Solvis"


class SolvisConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._email: str | None = None
        self._password: str | None = None
        self._devices: list[dict[str, Any]] = []
        self._device: dict[str, Any] = {}

    async def _login(self, email: str, password: str) -> tuple[list[dict[str, Any]], str | None]:
        client = SolvisPortalClient(async_get_clientsession(self.hass), email, password)
        try:
            await client.async_login()
            devices = await client.get_owned_devices()
        except SolvisMfaRequired:
            return [], "mfa"
        except SolvisAuthError:
            return [], "invalid_auth"
        except SolvisPortalError as err:
            _LOGGER.warning("SolvisPortal login failed: %s", err)
            return [], "cannot_connect"
        if not devices:
            return [], "no_devices"
        return devices, None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            devices, error = await self._login(user_input[CONF_EMAIL], user_input[CONF_PASSWORD])
            if error:
                errors["base"] = error
            else:
                self._email = user_input[CONF_EMAIL]
                self._password = user_input[CONF_PASSWORD]
                self._devices = devices
                if len(devices) == 1:
                    return await self._select(devices[0])
                return await self.async_step_device()
        return self.async_show_form(step_id="user", data_schema=_USER_SCHEMA, errors=errors)

    async def async_step_device(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            device = next(d for d in self._devices if _device_id(d) == user_input[CONF_DEVICE_ID])
            return await self._select(device)
        options = {_device_id(d): _device_label(d) for d in self._devices if _device_id(d)}
        return self.async_show_form(
            step_id="device",
            data_schema=vol.Schema({vol.Required(CONF_DEVICE_ID): vol.In(options)}),
        )

    async def _select(self, device: dict[str, Any]) -> ConfigFlowResult:
        await self.async_set_unique_id(_device_id(device))
        self._abort_if_unique_id_configured()
        self._device = device
        return await self.async_step_local()

    async def async_step_local(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Optional local access over Modbus TCP; can also be set later in the options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = (user_input.get(CONF_HOST) or "").strip()
            if not host:
                return self._create(self._device, {})
            error = await _check_modbus(host, user_input[CONF_PORT])
            if not error:
                return self._create(self._device, {CONF_HOST: host, CONF_PORT: user_input[CONF_PORT]})
            errors[CONF_HOST] = error
        return self.async_show_form(
            step_id="local",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_HOST): str,
                    vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
            errors=errors,
        )

    def _create(self, device: dict[str, Any], options: dict[str, Any]) -> ConfigFlowResult:
        device_id = _device_id(device)
        return self.async_create_entry(
            title=_device_label(device),
            data={
                CONF_EMAIL: self._email,
                CONF_PASSWORD: self._password,
                CONF_DEVICE_ID: device_id,
                CONF_DEVICE_LABEL: _device_label(device),
            },
            options=options,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            _devices, error = await self._login(entry.data[CONF_EMAIL], user_input[CONF_PASSWORD])
            if error:
                errors["base"] = error
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: Any) -> SolvisOptionsFlow:
        return SolvisOptionsFlow()


async def _check_modbus(host: str, port: int) -> str | None:
    """Error key if the controller does not answer on Modbus TCP."""
    client = ModbusClient(host, port)
    try:
        await client.read(False, 2)  # number of heating circuits
    except ModbusError as err:
        _LOGGER.warning("Modbus check of %s:%s failed: %s", host, port, err)
        return "modbus_refused" if err.code is not None else "modbus_unreachable"
    finally:
        client.close()
    return None


class SolvisOptionsFlow(OptionsFlow):
    """Options: writing allowed, optional local connection (Modbus TCP), values for the controller."""

    def __init__(self) -> None:
        self._base: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        options = self.config_entry.options
        if user_input is not None:
            host = (user_input.get(CONF_HOST) or "").strip()
            if host:
                error = await _check_modbus(host, user_input[CONF_PORT])
                if error:
                    errors[CONF_HOST] = error
            if not errors:
                self._base = {**user_input, CONF_HOST: host}
                if host:
                    return await self.async_step_inputs()
                return self.async_create_entry(data=self._base)
            options = user_input
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ALLOW_WRITE, default=options.get(CONF_ALLOW_WRITE, True)): bool,
                    vol.Optional(CONF_HOST, description={"suggested_value": options.get(CONF_HOST)}): str,
                    vol.Required(CONF_PORT, default=options.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=65535)
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_inputs(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Home Assistant sensors whose values go to the controller (newer firmware)."""
        if user_input is not None:
            return self.async_create_entry(data={**self._base, **user_input})
        options = self.config_entry.options
        schema = {}
        for key, (_address, kind) in INPUTS_TO_CONTROLLER.items():
            device_class = "temperature" if kind == "temp" else "power"
            schema[vol.Optional(key, description={"suggested_value": options.get(key)})] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor", device_class=device_class)
            )
        return self.async_show_form(step_id="inputs", data_schema=vol.Schema(schema))
