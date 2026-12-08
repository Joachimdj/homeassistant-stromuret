"""Opsætning: vælg dit netselskab, så tariffer og elafgift regnes med, eller kun spotprisen.

Under Indstillinger kan apparaterne i planlæggeren rettes til ens egne, som i appen.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .companies import GRID_COMPANIES, company_with_id
from .const import CONF_COMPANY, DOMAIN, SPOT_ONLY_PREFIX, appliance_settings
from .prices import HOUR_RANGE, KWH_RANGE

SPOT_ONLY = {
    "DK1": ("Kun spotpris – Vestdanmark (DK1)", "Spot price only – West Denmark (DK1)"),
    "DK2": ("Kun spotpris – Østdanmark (DK2)", "Spot price only – East Denmark (DK2)"),
}


def title_for(choice: str, danish: bool) -> str:
    company = company_with_id(choice)
    if company is not None:
        return f"Strømuret {company.name}"
    area = choice.removeprefix(SPOT_ONLY_PREFIX)
    return f"Strømuret {'spotpris' if danish else 'spot price'} {area}"


class StroemuretConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> StroemuretOptionsFlow:
        return StroemuretOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        danish = (self.hass.config.language or "").startswith("da")
        errors: dict[str, str] = {}
        if user_input is not None:
            choice = user_input.get(CONF_COMPANY)
            if choice:
                await self.async_set_unique_id(choice)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=title_for(choice, danish), data={CONF_COMPANY: choice})
            errors[CONF_COMPANY] = "no_company"

        companies = sorted(GRID_COMPANIES, key=lambda company: company.name.casefold())
        options = [SelectOptionDict(value=company.id, label=company.label(danish)) for company in companies]
        options += [
            SelectOptionDict(value=f"{SPOT_ONLY_PREFIX}{area}", label=labels[0] if danish else labels[1])
            for area, labels in SPOT_ONLY.items()
        ]
        # Valgfrit felt uden forvalg: et påkrævet felt får automatisk det første selskab i listen,
        # og så kunne man komme til at sende "Aal El-Net" af sted uden at have valgt.
        schema = vol.Schema(
            {
                vol.Optional(CONF_COMPANY): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN, sort=False)
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class StroemuretOptionsFlow(OptionsFlow):
    """Apparaterne i planlæggeren: om de vises, hvor længe en kørsel tager, og hvad den bruger."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={"appliances": user_input})

        hours = NumberSelector(NumberSelectorConfig(min=HOUR_RANGE[0], max=HOUR_RANGE[1], step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="h"))
        kwh = NumberSelector(NumberSelectorConfig(min=KWH_RANGE[0], max=KWH_RANGE[1], step=0.1, mode=NumberSelectorMode.BOX, unit_of_measurement="kWh"))
        fields = {}
        for appliance, shown in appliance_settings(self.config_entry.options):
            fields[vol.Required(appliance.id)] = section(
                vol.Schema(
                    {
                        vol.Required("shown", default=shown): BooleanSelector(),
                        vol.Required("hours", default=appliance.hours): hours,
                        vol.Required("kwh", default=appliance.kwh): kwh,
                    }
                ),
                {"collapsed": False},
            )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields))
