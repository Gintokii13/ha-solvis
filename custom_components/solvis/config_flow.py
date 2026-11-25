"""Config flow for Solvis."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SolvisAuthError, SolvisMfaRequired, SolvisPortalClient, SolvisPortalError
from .const import CONF_ALLOW_WRITE, CONF_DEVICE_ID, CONF_DEVICE_LABEL, DOMAIN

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
                    return await self._create(devices[0])
                return await self.async_step_device()
        return self.async_show_form(step_id="user", data_schema=_USER_SCHEMA, errors=errors)

    async def async_step_device(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            device = next(d for d in self._devices if _device_id(d) == user_input[CONF_DEVICE_ID])
            return await self._create(device)
        options = {_device_id(d): _device_label(d) for d in self._devices if _device_id(d)}
        return self.async_show_form(
            step_id="device",
            data_schema=vol.Schema({vol.Required(CONF_DEVICE_ID): vol.In(options)}),
        )

    async def _create(self, device: dict[str, Any]) -> ConfigFlowResult:
        device_id = _device_id(device)
        await self.async_set_unique_id(device_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=_device_label(device),
            data={
                CONF_EMAIL: self._email,
                CONF_PASSWORD: self._password,
                CONF_DEVICE_ID: device_id,
                CONF_DEVICE_LABEL: _device_label(device),
            },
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


class SolvisOptionsFlow(OptionsFlow):
    """Options: allow or forbid changing the heating controller."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_ALLOW_WRITE, True)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required(CONF_ALLOW_WRITE, default=current): bool}),
        )
