"""Strømuret: elprisen time for time med tariffer, og urkortet fra appen til dine dashboards."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CARD_FILE, CARD_URL, DOMAIN
from .coordinator import StroemuretConfigEntry, StroemuretCoordinator

PLATFORMS = [Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Gør urkortet tilgængeligt i alle dashboards, uden at det skal tilføjes som ressource."""
    integration = await async_get_integration(hass, DOMAIN)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(Path(__file__).parent / "frontend" / CARD_FILE), cache_headers=False)]
    )
    # Versionen i adressen sørger for, at browseren henter kortet igen efter en opdatering.
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: StroemuretConfigEntry) -> bool:
    coordinator = StroemuretCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # Prisen skifter på slaget: hent (fra det gemte) og opdatér sensorerne lige efter hver hele time.
    async def on_the_hour(now: datetime) -> None:
        await coordinator.async_refresh()

    entry.async_on_unload(async_track_time_change(hass, on_the_hour, minute=0, second=1))
    # Rettes apparaterne, sættes integrationen op igen, så sensorerne følger med.
    entry.async_on_unload(entry.add_update_listener(_options_changed))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _options_changed(hass: HomeAssistant, entry: StroemuretConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: StroemuretConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
