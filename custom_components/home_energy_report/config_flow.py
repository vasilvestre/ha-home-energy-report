"""Config and options flow."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import CONF_NOTIFY_SERVICE, DOMAIN
from .text import t


class HomeEnergyReportConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Single-instance config flow."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance")
        if user_input is not None:
            return self.async_create_entry(title="Home Energy Report", data={})
        return self.async_show_form(step_id="user", data_schema=vol.Schema({}))

    @staticmethod
    def async_get_options_flow(config_entry):
        return HomeEnergyReportOptionsFlow()


class HomeEnergyReportOptionsFlow(config_entries.OptionsFlow):
    """Choose where the monthly summary goes."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        lang = "fr" if (self.hass.config.language or "").startswith("fr") else "en"
        services = self.hass.services.async_services().get("notify", {})
        options = [
            {
                "value": "",
                "label": t(
                    lang,
                    "Notification persistante uniquement",
                    "Persistent notification only",
                ),
            }
        ]
        options.extend({"value": name, "label": name} for name in sorted(services))
        current = self.config_entry.options.get(CONF_NOTIFY_SERVICE, "")

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(CONF_NOTIFY_SERVICE, default=current): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options,
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
        )
