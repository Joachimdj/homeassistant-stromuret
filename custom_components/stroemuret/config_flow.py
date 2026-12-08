"""Opsætning: vælg dit netselskab, så tariffer og elafgift regnes med, eller kun spotprisen."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .companies import GRID_COMPANIES, company_with_id
from .const import CONF_COMPANY, DOMAIN, SPOT_ONLY_PREFIX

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

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        danish = (self.hass.config.language or "").startswith("da")
        if user_input is not None:
            choice = user_input[CONF_COMPANY]
            await self.async_set_unique_id(choice)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=title_for(choice, danish), data={CONF_COMPANY: choice})

        companies = sorted(GRID_COMPANIES, key=lambda company: company.name.casefold())
        options = [SelectOptionDict(value=company.id, label=company.label(danish)) for company in companies]
        options += [
            SelectOptionDict(value=f"{SPOT_ONLY_PREFIX}{area}", label=labels[0] if danish else labels[1])
            for area, labels in SPOT_ONLY.items()
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_COMPANY): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN, sort=False)
                )
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)
