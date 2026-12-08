#!/usr/bin/env python3
"""Henter rigtige priser og tariffer og skriver dem som elpris-sensorens tilstand til dev/preview-state.json.

Bruges af dev/preview.html til at se urkortet uden Home Assistant.
Kør:  python3 dev/make_preview_data.py [GLN]   (standard: Radius)
"""
import json
import sys
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tests"))
from test_prices import companies, prices  # noqa: E402  (indlæser modulerne uden Home Assistant)


def get(dataset: str, filters: dict, query: dict) -> dict:
    params = {**query, "filter": json.dumps(filters, separators=(",", ":"), sort_keys=True)}
    url = f"https://api.energidataservice.dk/dataset/{dataset}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "Stroemuret-dev"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


company = companies.company_with_id(sys.argv[1] if len(sys.argv) > 1 else "5790000705689")
now = datetime.now(UTC)
end = (now.astimezone(prices.DK) + timedelta(days=2)).date().isoformat()
spot = prices.decode_spot(get(
    "DayAheadPrices", {"PriceArea": ["DK1", "DK2"]},
    {"start": f"{prices.day_name(now)}T00:00", "end": f"{end}T00:00", "columns": "TimeUTC,PriceArea,DayAheadPriceDKK", "sort": "TimeUTC asc", "limit": "500"},
))
days = prices.spot_days(spot[company.area])
codes = [*company.tariff_codes, *([company.discount_code] if company.discount_code else []), prices.TRANSMISSION_CODE, prices.SYSTEM_CODE, prices.ELECTRICITY_TAX_CODE]
records = [prices.ChargeRecord.from_json(r) for r in get(
    "DatahubPricelist", {"GLN_Number": [company.gln, prices.ENERGINET_GLN], "ChargeTypeCode": codes}, {"sort": "ValidFrom desc", "limit": "500"},
)["records"]]

snapshot = prices.Snapshot(days[prices.day_name(now)], days.get(prices.day_name(prices.next_day(now))), prices.Tariffs(company, records))
hour, level = snapshot.at(now)
state = {
    "entity_id": "sensor.stromuret_radius_elpris",
    "state": str(round(hour.price, 4)),
    "attributes": {
        "unit_of_measurement": "DKK/kWh",
        "level": level.value,
        "includes_fees": snapshot.includes_fees,
        "grid_company": company.name,
        "appliances": [{"id": a.id, "hours": a.hours, "kwh": a.kwh, "estimate": True} for a in prices.APPLIANCES],
        "prices": [
            {"start": h.start.astimezone(prices.DK).isoformat(), "price": round(h.price, 4), "fees": round(h.fees, 4), "level": lv.value}
            for h, lv in snapshot.hours()
        ],
    },
}
(HERE / "preview-state.json").write_text(json.dumps(state, indent=1, ensure_ascii=False))
print(f"{company.name}: {len(state['attributes']['prices'])} timer, med tariffer: {snapshot.includes_fees}, nu {hour.price:.2f} kr ({level.value})")
