"""Adgang til Energinets Energi Data Service.

Tjenesten tillader cirka ét kald i minuttet pr. datasæt, så der hentes meget ad gangen, og svarene gemmes.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from aiohttp import ClientSession, ClientTimeout

from .companies import GridCompany
from .prices import (
    DK,
    ELECTRICITY_TAX_CODE,
    ENERGINET_GLN,
    SYSTEM_CODE,
    TRANSMISSION_CODE,
    ChargeRecord,
    RawPrice,
    day_name,
    decode_spot,
)

BASE_URL = "https://api.energidataservice.dk/dataset/"
TIMEOUT = ClientTimeout(total=30)


class EnergiDataServiceError(Exception):
    """Tjenesten svarede ikke, eller svaret kunne ikke bruges."""


class RateLimited(EnergiDataServiceError):
    """Der er spurgt for tit. Prøv igen om `retry_after`."""

    def __init__(self, retry_after: timedelta) -> None:
        super().__init__(f"Energi Data Service beder om en pause på {retry_after}")
        self.retry_after = retry_after


async def _get(session: ClientSession, dataset: str, filters: dict[str, list[str]], query: dict[str, str]) -> dict[str, Any]:
    params = {**query, "filter": json.dumps(filters, separators=(",", ":"), sort_keys=True)}
    async with session.get(BASE_URL + dataset, params=params, headers={"Accept": "application/json"}, timeout=TIMEOUT) as response:
        if response.status == 429:
            seconds = response.headers.get("Retry-After", "60")
            raise RateLimited(timedelta(seconds=int(seconds) if seconds.isdigit() else 60))
        if response.status != 200:
            raise EnergiDataServiceError(f"Energi Data Service svarede {response.status}")
        payload = await response.json()
    if not isinstance(payload, dict):
        raise EnergiDataServiceError("Uventet svar fra Energi Data Service")
    return payload


async def fetch_spot(session: ClientSession, now: datetime) -> dict[str, list[RawPrice]]:
    """Dagens og morgendagens spotpriser for begge prisområder i ét kald (datasættet DayAheadPrices)."""
    end = (now.astimezone(DK) + timedelta(days=2)).date().isoformat()
    payload = await _get(
        session,
        "DayAheadPrices",
        {"PriceArea": ["DK1", "DK2"]},
        {
            # start og end tolkes af tjenesten i dansk tid.
            "start": f"{day_name(now)}T00:00",
            "end": f"{end}T00:00",
            "columns": "TimeUTC,PriceArea,DayAheadPriceDKK",
            "sort": "TimeUTC asc",
            "limit": "500",
        },
    )
    return decode_spot(payload)


async def fetch_tariffs(session: ClientSession, company: GridCompany) -> list[ChargeRecord]:
    """Netselskabets tarif og Energinets tariffer og elafgift (datasættet DatahubPricelist)."""
    codes = [*company.tariff_codes, *([company.discount_code] if company.discount_code else []), TRANSMISSION_CODE, SYSTEM_CODE, ELECTRICITY_TAX_CODE]
    payload = await _get(
        session,
        "DatahubPricelist",
        {"GLN_Number": [company.gln, ENERGINET_GLN], "ChargeTypeCode": codes},
        {"sort": "ValidFrom desc", "limit": "500"},
    )
    records = [ChargeRecord.from_json(record) for record in payload.get("records", [])]
    if not records:
        raise EnergiDataServiceError("Ingen tariffer fra Energi Data Service")
    return records
