"""Config flow for Cherubini Cloud."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import CherubiniAuthError, CherubiniCloud, CherubiniError
from .const import (
    CONF_DEVICES,
    CONF_KIND,
    CONF_PID,
    CONF_UID,
    CONF_VID,
    DEFAULT_PID,
    DEFAULT_VID,
    DOMAIN,
    KIND_AWNING,
    KINDS,
    WIFI_PIDS,
)

CONF_MOTORS = "motors"
CONF_MANUAL_UID = "manual_uid"

CREDENTIALS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
    }
)


def _kind_selector() -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(options=KINDS, translation_key="kind", mode=SelectSelectorMode.DROPDOWN))


def _pid_selector() -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=[SelectOptionDict(value=k, label=v) for k, v in WIFI_PIDS.items()],
            mode=SelectSelectorMode.DROPDOWN,
            custom_value=True,
        )
    )


async def _try_login(hass, username: str, password: str) -> tuple[CherubiniCloud, list[str]]:
    api = CherubiniCloud(async_get_clientsession(hass), username, password)
    await api.login()
    status = await api.get_status()
    return api, sorted(status)


class CherubiniConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._credentials: dict[str, Any] = {}
        self._found: list[str] = []
        self._home_id: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the BT Remote / Meta account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                api, self._found = await _try_login(
                    self.hass, user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
                )
            except CherubiniAuthError:
                errors["base"] = "invalid_auth"
            except CherubiniError:
                errors["base"] = "cannot_connect"
            else:
                self._home_id = api.home_id
                await self.async_set_unique_id(api.home_id or user_input[CONF_USERNAME].lower())
                self._abort_if_unique_id_configured()
                self._credentials = user_input
                return await self.async_step_motors()
        return self.async_show_form(step_id="user", data_schema=CREDENTIALS_SCHEMA, errors=errors)

    async def async_step_motors(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the motors to add and their type."""
        errors: dict[str, str] = {}
        if user_input is not None:
            uids = list(user_input.get(CONF_MOTORS, []))
            manual = (user_input.get(CONF_MANUAL_UID) or "").strip()
            if manual and manual not in uids:
                uids.append(manual)
            if not uids:
                errors["base"] = "no_motors"
            else:
                devices = [
                    {
                        CONF_UID: uid,
                        CONF_NAME: user_input.get(CONF_NAME) if len(uids) == 1 else None,
                        CONF_KIND: user_input[CONF_KIND],
                        CONF_PID: user_input[CONF_PID],
                        CONF_VID: DEFAULT_VID,
                    }
                    for uid in uids
                ]
                return self.async_create_entry(
                    title=self._credentials[CONF_USERNAME],
                    data=self._credentials,
                    options={CONF_DEVICES: devices},
                )

        schema: dict[Any, Any] = {}
        if self._found:
            schema[vol.Optional(CONF_MOTORS, default=self._found)] = SelectSelector(
                SelectSelectorConfig(options=self._found, multiple=True, mode=SelectSelectorMode.LIST)
            )
        schema[vol.Optional(CONF_MANUAL_UID)] = str
        schema[vol.Optional(CONF_NAME)] = str
        schema[vol.Required(CONF_KIND, default=KIND_AWNING)] = _kind_selector()
        schema[vol.Required(CONF_PID, default=DEFAULT_PID)] = _pid_selector()
        return self.async_show_form(
            step_id="motors",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={"found": str(len(self._found))},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Credentials stopped working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for new credentials."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await _try_login(self.hass, user_input[CONF_USERNAME], user_input[CONF_PASSWORD])
            except CherubiniAuthError:
                errors["base"] = "invalid_auth"
            except CherubiniError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(self._get_reauth_entry(), data_updates=user_input)
        return self.async_show_form(step_id="reauth_confirm", data_schema=CREDENTIALS_SCHEMA, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Options: motor type and model."""
        return CherubiniOptionsFlow()


class CherubiniOptionsFlow(OptionsFlow):
    """Change the type/model of each motor, add or remove motors."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        devices: list[dict[str, Any]] = list(self.config_entry.options.get(CONF_DEVICES, []))
        if user_input is not None:
            new: list[dict[str, Any]] = []
            for dev in devices:
                uid = dev[CONF_UID]
                if not user_input.get(f"keep_{uid}", True):
                    continue
                new.append(
                    {
                        **dev,
                        CONF_KIND: user_input.get(f"kind_{uid}", dev.get(CONF_KIND, KIND_AWNING)),
                        CONF_PID: user_input.get(f"pid_{uid}", dev.get(CONF_PID, DEFAULT_PID)),
                    }
                )
            manual = (user_input.get(CONF_MANUAL_UID) or "").strip()
            if manual and all(d[CONF_UID] != manual for d in new):
                new.append({CONF_UID: manual, CONF_KIND: KIND_AWNING, CONF_PID: DEFAULT_PID, CONF_VID: DEFAULT_VID})
            return self.async_create_entry(data={CONF_DEVICES: new})

        schema: dict[Any, Any] = {}
        for dev in devices:
            uid = dev[CONF_UID]
            schema[vol.Required(f"keep_{uid}", default=True)] = bool
            schema[vol.Required(f"kind_{uid}", default=dev.get(CONF_KIND, KIND_AWNING))] = _kind_selector()
            schema[vol.Required(f"pid_{uid}", default=dev.get(CONF_PID, DEFAULT_PID))] = _pid_selector()
        schema[vol.Optional(CONF_MANUAL_UID)] = str
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema),
            description_placeholders={"motors": ", ".join(d[CONF_UID] for d in devices) or "-"},
        )
