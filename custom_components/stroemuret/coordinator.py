"""Henter priser og tariffer og holder dem opdateret."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from aiohttp import ClientError, ClientSession

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .api import EnergiDataServiceError, RateLimited, fetch_spot, fetch_tariffs
from .companies import GridCompany, company_with_id
from .const import CONF_COMPANY, DOMAIN, SPOT_ONLY_PREFIX, TARIFF_MAXIMUM_AGE, UPDATE_INTERVAL, shown_appliances
from .prices import DK, PUBLICATION_HOUR, DayPrices, Snapshot, Tariffs, day_name, next_day, spot_days

_LOGGER = logging.getLogger(__name__)

type StroemuretConfigEntry = ConfigEntry[StroemuretCoordinator]


class SpotStore:
    """Spotpriserne for begge prisområder, delt af alle opsætninger, så tjenesten kun spørges én gang.

    Offentliggjorte priser ændrer sig ikke, så et hentet døgn bruges, til det er gået.
    """

    def __init__(self, session: ClientSession) -> None:
        self._session = session
        self._lock = asyncio.Lock()
        self._days: dict[tuple[str, str], DayPrices] = {}
        self._not_before: datetime | None = None

    async def days(self, area: str, now: datetime) -> tuple[DayPrices | None, DayPrices | None]:
        """Dagens og morgendagens spotpriser. Der hentes kun, når noget mangler og kan være offentliggjort."""
        today_name, tomorrow_name = day_name(now), day_name(next_day(now))
        async with self._lock:
            today = self._days.get((area, today_name))
            tomorrow = self._days.get((area, tomorrow_name))
            tomorrow_may_exist = now.astimezone(DK).hour >= PUBLICATION_HOUR
            if today is not None and (tomorrow is not None or not tomorrow_may_exist):
                return today, tomorrow
            if self._not_before is not None and now < self._not_before:
                if today is None:
                    raise RateLimited(self._not_before - now)
                return today, tomorrow

            try:
                downloaded = await fetch_spot(self._session, now)
            except RateLimited as error:
                self._not_before = now + error.retry_after
                if today is None:
                    raise
                return today, tomorrow
            except (ClientError, TimeoutError, EnergiDataServiceError):
                # Mangler kun morgendagen, kan i dag stadig vises.
                if today is None:
                    raise
                return today, tomorrow

            for downloaded_area, prices in downloaded.items():
                for name, day in spot_days(prices).items():
                    self._days[(downloaded_area, name)] = day
            # Gamle døgn ryddes væk.
            self._days = {key: day for key, day in self._days.items() if key[1] >= today_name}
            return self._days.get((area, today_name)), self._days.get((area, tomorrow_name))


SPOT_STORE: HassKey[SpotStore] = HassKey(DOMAIN)


class StroemuretCoordinator(DataUpdateCoordinator[Snapshot]):
    """Priserne for ét netselskab, eller kun spotprisen for et prisområde."""

    config_entry: StroemuretConfigEntry

    def __init__(self, hass: HomeAssistant, entry: StroemuretConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        choice: str = entry.data[CONF_COMPANY]
        self.company: GridCompany | None = company_with_id(choice)
        self.area: str = self.company.area if self.company else choice.removeprefix(SPOT_ONLY_PREFIX)
        # Nøglen bruges til enhedens og sensorernes unikke id.
        self.key: str = self.company.gln if self.company else f"{SPOT_ONLY_PREFIX}{self.area}"
        # Planlæggerens apparater med brugerens egne tal (ændres de, sættes integrationen op igen).
        self.appliances = shown_appliances(entry.options)
        self._session = async_get_clientsession(hass)
        if SPOT_STORE not in hass.data:
            hass.data[SPOT_STORE] = SpotStore(self._session)
        self._store = hass.data[SPOT_STORE]
        self._tariffs: Tariffs | None = None
        self._tariffs_fetched: datetime | None = None
        self._tariffs_not_before: datetime | None = None

    async def _async_update_data(self) -> Snapshot:
        now = dt_util.utcnow()
        try:
            today, tomorrow = await self._store.days(self.area, now)
        except (ClientError, TimeoutError, EnergiDataServiceError) as error:
            raise UpdateFailed(f"Kunne ikke hente elpriser: {error}") from error
        if today is None:
            raise UpdateFailed("Dagens priser findes ikke i Energi Data Service endnu")
        return Snapshot(today, tomorrow, await self._current_tariffs(now))

    async def _current_tariffs(self, now: datetime) -> Tariffs | None:
        """Tarifferne hentes højst to gange i døgnet. Ældre tariffer er bedre end ingen: de har selv en gyldighedsperiode."""
        if self.company is None:
            return None
        fresh = self._tariffs_fetched is not None and now - self._tariffs_fetched < TARIFF_MAXIMUM_AGE
        waiting = self._tariffs_not_before is not None and now < self._tariffs_not_before
        if fresh or waiting:
            return self._tariffs
        try:
            records = await fetch_tariffs(self._session, self.company)
        except RateLimited as error:
            self._tariffs_not_before = now + error.retry_after
        except (ClientError, TimeoutError, EnergiDataServiceError) as error:
            # Uden tariffer vises spotprisen, og der prøves igen ved næste opdatering.
            _LOGGER.debug("Kunne ikke hente tariffer for %s: %s", self.company.name, error)
            self._tariffs_not_before = now + timedelta(minutes=5)
        else:
            self._tariffs = Tariffs(self.company, records)
            self._tariffs_fetched = now
        return self._tariffs
