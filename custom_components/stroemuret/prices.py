"""Prisberegningen fra Strømuret-appen: timepriser, tariffer, elafgift, moms og niveauer.

Modulet kender ikke Home Assistant, så det kan testes for sig (se tests/). Det følger Android-appens
model/Prices.kt og model/Tariffs.kt linje for linje, så integrationen og appen viser de samme tal.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from .companies import GridCompany

# Alle klokkeslæt regnes i dansk tid, uanset hvor Home Assistant står.
DK = ZoneInfo("Europe/Copenhagen")

VAT_FACTOR = 1.25

# Er forskellen mellem dagens laveste og højeste pris mindre end dette (kr/kWh),
# giver det ikke mening at kalde noget billigt eller dyrt.
MINIMUM_SPREAD = 0.10

# Et døgn har mindst 23 timer, også når uret stilles frem.
MINIMUM_HOURS = 23

# Næste døgns priser offentliggøres omkring kl. 13, så der spørges først fra kl. 12.
PUBLICATION_HOUR = 12

# Energinet står for transmissions- og systemtarif og registrerer elafgiften.
ENERGINET_GLN = "5790000432752"
TRANSMISSION_CODE = "40000"
SYSTEM_CODE = "41000"
ELECTRICITY_TAX_CODE = "EA-001"


class Level(StrEnum):
    """Grøn er den billigste tredjedel af dagens prisspænd, rød den dyreste."""

    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"


def day_name(moment: datetime) -> str:
    """"2026-11-25" i dansk tid."""
    return moment.astimezone(DK).date().isoformat()


def next_day(moment: datetime) -> datetime:
    """Samme klokkeslæt i morgen, dansk tid (også når uret stilles om)."""
    return (moment.astimezone(DK) + timedelta(days=1)).astimezone(UTC)


@dataclass(frozen=True)
class RawPrice:
    """Én spotpris for et kvarter eller en time, i kr. pr. kWh uden moms."""

    dkk_per_kwh: float
    start: datetime


@dataclass(frozen=True)
class HourPrice:
    """Prisen for én time, i kr. pr. kWh inkl. moms."""

    start: datetime
    price: float
    # Den del af prisen, der er tariffer og elafgift. 0, når kun spotprisen vises.
    fees: float = 0.0

    @property
    def end(self) -> datetime:
        return self.start + timedelta(hours=1)

    @property
    def hour(self) -> int:
        """Klokkeslæt i dansk tid, 0..23."""
        return self.start.astimezone(DK).hour

    def contains(self, moment: datetime) -> bool:
        return self.start <= moment < self.end


class DayPrices:
    """Et døgns timepriser og vurderingen af dem."""

    def __init__(self, hours: list[HourPrice]) -> None:
        self.hours = sorted(hours, key=lambda hour: hour.start)
        self.cheapest = min(self.hours, key=lambda hour: hour.price)
        self.most_expensive = max(self.hours, key=lambda hour: hour.price)

    @classmethod
    def of(cls, hours: list[HourPrice]) -> DayPrices | None:
        return cls(hours) if hours else None

    @classmethod
    def from_raw(cls, raw: list[RawPrice]) -> DayPrices | None:
        """Samler priserne til hele timer, så både time- og kvarterspriser virker."""
        # Dansk tid afviger altid et helt antal timer fra UTC, så timegrænserne kan findes direkte.
        buckets: dict[int, list[float]] = defaultdict(list)
        for price in raw:
            buckets[int(price.start.timestamp()) // 3600].append(price.dkk_per_kwh)
        hours = [
            HourPrice(datetime.fromtimestamp(bucket * 3600, UTC), sum(values) / len(values) * VAT_FACTOR)
            for bucket, values in buckets.items()
        ]
        return cls.of(hours)

    def adding(self, tariffs: Tariffs) -> DayPrices | None:
        """Spotpriserne med tariffer, elafgift og moms lagt oven i. `None`, hvis en af timerne mangler tariffer."""
        total = []
        for hour in self.hours:
            charge = tariffs.charge(hour.start)
            if charge is None:
                return None
            fees = charge * VAT_FACTOR
            total.append(replace(hour, price=hour.price + fees, fees=fees))
        return DayPrices.of(total)

    def level(self, hour: HourPrice) -> Level:
        if hour.price <= 0:
            return Level.GREEN
        spread = self.most_expensive.price - self.cheapest.price
        if spread < MINIMUM_SPREAD:
            return Level.YELLOW
        if hour.price <= self.cheapest.price + spread / 3:
            return Level.GREEN
        if hour.price >= self.most_expensive.price - spread / 3:
            return Level.RED
        return Level.YELLOW

    def hour_at(self, moment: datetime) -> HourPrice | None:
        return next((hour for hour in self.hours if hour.contains(moment)), None)


@dataclass(frozen=True)
class DialSlot:
    """Én plads på urskiven."""

    hour: HourPrice
    # Vurderet ud fra priserne på timens egen dag.
    level: Level
    # Timen er gået. Den står der kun, indtil morgendagens pris kendes.
    is_past: bool


# --- Tariffer ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ChargeRecord:
    """Én tarif eller afgift fra Energinets DataHub, i kr. pr. kWh uden moms."""

    gln: str
    code: str
    # "2026-10-01T00:00:00" i dansk tid.
    valid_from: str
    # Første tidspunkt, hvor prisen ikke længere gælder. `None` = gælder indtil videre.
    valid_to: str | None
    # Prisen for time 0..23. Er prisen ens hele døgnet, findes ofte kun den første.
    hourly: tuple[float | None, ...]

    @classmethod
    def from_json(cls, record: dict[str, Any]) -> ChargeRecord:
        return cls(
            gln=str(record["GLN_Number"]),
            code=str(record["ChargeTypeCode"]),
            valid_from=str(record["ValidFrom"]),
            valid_to=record.get("ValidTo"),
            hourly=tuple(record.get(f"Price{number}") for number in range(1, 25)),
        )

    def applies(self, day: str) -> bool:
        """`day` er en dato som "2026-11-25"."""
        if self.valid_from[:10] > day:
            return False
        return self.valid_to is None or day < self.valid_to[:10]

    def price(self, hour: int) -> float | None:
        value = self.hourly[hour]
        return value if value is not None else self.hourly[0]


class Tariffs:
    """De tariffer og afgifter, der lægges oven i spotprisen hos ét netselskab."""

    def __init__(self, company: GridCompany, records: list[ChargeRecord]) -> None:
        self.company = company
        self.records = records

    def charge(self, at: datetime) -> float | None:
        """Samlet tarif og elafgift for timen i kr/kWh uden moms. `None`, hvis en af de faste dele mangler."""
        moment = at.astimezone(DK)
        day = moment.date().isoformat()
        required = [(self.company.gln, code) for code in self.company.tariff_codes] + [
            (ENERGINET_GLN, TRANSMISSION_CODE),
            (ENERGINET_GLN, SYSTEM_CODE),
            (ENERGINET_GLN, ELECTRICITY_TAX_CODE),
        ]
        total = 0.0
        for gln, code in required:
            price = self._price(gln, code, day, moment.hour)
            if price is None:
                return None
            total += price
        # En rabat (negativ tarif) gælder kun i perioder, så den må gerne mangle.
        if self.company.discount_code:
            total += self._price(self.company.gln, self.company.discount_code, day, moment.hour) or 0.0
        return total

    def _price(self, gln: str, code: str, day: str, hour: int) -> float | None:
        matching = [record for record in self.records if record.gln == gln and record.code == code and record.applies(day)]
        if not matching:
            return None
        return max(matching, key=lambda record: record.valid_from).price(hour)


# --- Det, der vises ---------------------------------------------------------------------


class Snapshot:
    """I dag og eventuelt i morgen, med tariffer når de kendes for begge dage, ellers kun spotpris."""

    def __init__(self, today: DayPrices, tomorrow: DayPrices | None, tariffs: Tariffs | None) -> None:
        total = today.adding(tariffs) if tariffs else None
        if total is not None:
            self.today = total
            # Kan morgendagen ikke få tariffer, udelades den, så de to dage aldrig vises på hvert sit grundlag.
            self.tomorrow = tomorrow.adding(tariffs) if tomorrow and tariffs else None
            self.includes_fees = True
        else:
            self.today = today
            self.tomorrow = tomorrow
            self.includes_fees = False

    @property
    def days(self) -> list[DayPrices]:
        return [day for day in (self.today, self.tomorrow) if day is not None]

    def hours(self) -> list[tuple[HourPrice, Level]]:
        """Alle timer i begge døgn med niveauet fra deres egen dag."""
        return [(hour, day.level(hour)) for day in self.days for hour in day.hours]

    def at(self, moment: datetime) -> tuple[HourPrice, Level] | None:
        for day in self.days:
            hour = day.hour_at(moment)
            if hour is not None:
                return hour, day.level(hour)
        return None

    def dial_slots(self, now: datetime) -> list[DialSlot]:
        """Urskiven viser det næste døgn: for hvert klokkeslæt den første time, der ikke er gået."""
        slots: dict[int, DialSlot] = {}
        for hour, level in self.hours():
            existing = slots.get(hour.hour)
            # Timerne kommer i tidsrækkefølge, så en gået time viger for en senere.
            if existing is not None and not existing.is_past:
                continue
            slots[hour.hour] = DialSlot(hour, level, is_past=hour.end <= now)
        return sorted(slots.values(), key=lambda slot: slot.hour.start)

    def cheapest_ahead(self, now: datetime) -> DialSlot | None:
        """Den billigste time på urskiven, der ikke er gået. Den aktuelle time tæller med."""
        ahead = [slot for slot in self.dial_slots(now) if not slot.is_past]
        return min(ahead, key=lambda slot: slot.hour.price, default=None)


# --- Energi Data Service ----------------------------------------------------------------


def decode_spot(payload: dict[str, Any]) -> dict[str, list[RawPrice]]:
    """Kvarterspriser i kr. pr. MWh fra datasættet DayAheadPrices bliver til kr. pr. kWh pr. prisområde."""
    prices: dict[str, list[RawPrice]] = defaultdict(list)
    for record in payload.get("records", []):
        area = record.get("PriceArea")
        value = record.get("DayAheadPriceDKK")
        if area not in ("DK1", "DK2") or value is None:
            continue
        start = datetime.fromisoformat(record["TimeUTC"]).replace(tzinfo=UTC)
        prices[area].append(RawPrice(float(value) / 1000, start))
    return dict(prices)


def spot_days(prices: list[RawPrice]) -> dict[str, DayPrices]:
    """Hele døgn ud af priserne, efter dansk dato. Ufuldstændige døgn springes over."""
    by_day: dict[str, list[RawPrice]] = defaultdict(list)
    for price in prices:
        by_day[day_name(price.start)].append(price)
    days = {}
    for name, raw in by_day.items():
        day = DayPrices.from_raw(raw)
        if day is not None and len(day.hours) >= MINIMUM_HOURS:
            days[name] = day
    return days


# --- Planlæggeren: hvornår skal du tænde? -----------------------------------------------


@dataclass(frozen=True)
class Appliance:
    """Noget, man selv kan vælge tidspunktet for: hvor mange hele timer en kørsel tager, og hvad den bruger."""

    id: str
    hours: int
    kwh: float

    @property
    def is_estimate(self) -> bool:
        """Tallene er stadig appens skøn og ikke brugerens egne."""
        return self in APPLIANCES


# Appens skøn, indtil brugeren retter dem til sine egne apparater.
APPLIANCES: tuple[Appliance, ...] = (
    Appliance("dishwasher", 2, 1.0),
    Appliance("washer", 2, 0.8),
    Appliance("dryer", 2, 2.0),
    Appliance("ev", 4, 40.0),
)
HOUR_RANGE = (1, 12)
KWH_RANGE = (0.1, 150.0)

# Under 5 øre er ikke værd at vente på.
WORTH_WAITING = 0.05


@dataclass(frozen=True)
class Plan:
    """Det billigste tidspunkt at starte, og hvad man sparer i forhold til at starte nu."""

    hours: tuple[HourPrice, ...]
    # Anslået pris i kroner ved start i det billigste vindue.
    cost: float
    # Anslået pris i kroner ved start nu.
    cost_now: float

    @property
    def start(self) -> datetime:
        return self.hours[0].start

    @property
    def end(self) -> datetime:
        return self.hours[-1].end

    @property
    def saving(self) -> float:
        return max(0.0, self.cost_now - self.cost)

    @property
    def is_best_now(self) -> bool:
        return self.saving < WORTH_WAITING


def best_plan(appliance: Appliance, hours: list[HourPrice], now: datetime) -> Plan | None:
    """Billigste sammenhængende timer med start inden for det næste døgn.

    `None`, hvis der ikke er priser nok til en hel kørsel fra nu.
    """
    upcoming = sorted((hour for hour in hours if hour.end > now), key=lambda hour: hour.start)
    length = appliance.hours
    if len(upcoming) < length:
        return None

    def window(index: int) -> tuple[HourPrice, ...] | None:
        part = upcoming[index : index + length]
        unbroken = all(later.start == earlier.end for earlier, later in zip(part, part[1:]))
        return tuple(part) if unbroken else None

    def cost(hours_in_window: tuple[HourPrice, ...]) -> float:
        return sum(hour.price for hour in hours_in_window) / length * appliance.kwh

    first = window(0)
    if first is None:
        return None
    horizon = first[0].start + timedelta(hours=24)
    best = first
    for index in range(1, len(upcoming) - length + 1):
        if upcoming[index].start >= horizon:
            continue
        candidate = window(index)
        if candidate is not None and cost(candidate) < cost(best):
            best = candidate
    return Plan(best, cost(best), cost(first))


def plan_for(snapshot: Snapshot, appliance: Appliance, now: datetime) -> Plan | None:
    """Planen ud fra alle kendte timer i dag og i morgen."""
    return best_plan(appliance, [hour for hour, _ in snapshot.hours()], now)
