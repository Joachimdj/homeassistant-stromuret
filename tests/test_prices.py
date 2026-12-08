"""Tests af prisberegningen. Kræver ikke Home Assistant.

Kør:  python3 -m unittest discover tests
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components" / "stroemuret"


def load(name: str):
    """Indlæser et modul uden pakkens __init__.py, som kræver Home Assistant."""
    spec = importlib.util.spec_from_file_location(f"stroemuret_{name}", PACKAGE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


prices = load("prices")
companies = load("companies")

RADIUS = companies.company_with_id("5790000705689")
CERIUS = companies.company_with_id("5790000705184")


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


def day_of(start_utc: str, values: list[float]) -> prices.DayPrices:
    """Et døgn af timepriser (kr/kWh uden moms), der starter på det givne UTC-tidspunkt."""
    start = utc(start_utc)
    return prices.DayPrices.from_raw([prices.RawPrice(value, start + timedelta(hours=i)) for i, value in enumerate(values)])


def charge(gln: str, code: str, valid_from: str, valid_to: str | None, *hourly: float) -> prices.ChargeRecord:
    padded = tuple(hourly) + (None,) * (24 - len(hourly))
    return prices.ChargeRecord(gln, code, valid_from, valid_to, padded)


def energinet(valid_from: str = "2026-01-01T00:00:00") -> list[prices.ChargeRecord]:
    return [
        charge(prices.ENERGINET_GLN, prices.TRANSMISSION_CODE, valid_from, None, 0.1),
        charge(prices.ENERGINET_GLN, prices.SYSTEM_CODE, valid_from, None, 0.05),
        charge(prices.ENERGINET_GLN, prices.ELECTRICITY_TAX_CODE, valid_from, None, 0.01),
    ]


class HoursTests(unittest.TestCase):
    def test_quarter_hours_become_the_hourly_average_with_vat(self):
        start = utc("2026-12-07T23:00:00")  # kl. 00 dansk tid
        raw = [prices.RawPrice(value, start + timedelta(minutes=15 * i)) for i, value in enumerate([1.0, 2.0, 3.0, 4.0])]
        day = prices.DayPrices.from_raw(raw)
        self.assertEqual(len(day.hours), 1)
        self.assertAlmostEqual(day.hours[0].price, 2.5 * 1.25)
        self.assertEqual(day.hours[0].hour, 0)
        self.assertEqual(prices.day_name(day.hours[0].start), "2026-12-08")

    def test_levels_split_the_day_in_thirds(self):
        day = day_of("2026-12-07T23:00:00", [0.0, 0.2, 0.5, 0.9] + [0.45] * 20)
        levels = [day.level(hour) for hour in day.hours[:4]]
        self.assertEqual(levels, [prices.Level.GREEN, prices.Level.GREEN, prices.Level.YELLOW, prices.Level.RED])

    def test_flat_day_is_average_and_free_power_is_cheap(self):
        flat = day_of("2026-12-07T23:00:00", [1.0] * 23 + [1.05])
        self.assertTrue(all(flat.level(hour) == prices.Level.YELLOW for hour in flat.hours))
        negative = day_of("2026-12-07T23:00:00", [-0.1] + [1.0] * 23)
        self.assertEqual(negative.level(negative.hours[0]), prices.Level.GREEN)

    def test_daylight_saving_day_with_23_hours_counts(self):
        # 29. marts 2026 stilles uret frem: døgnet starter kl. 23 UTC og har 23 timer.
        start = utc("2026-03-28T23:00:00")
        raw = [prices.RawPrice(1.0, start + timedelta(hours=i)) for i in range(23)]
        days = prices.spot_days(raw)
        self.assertIn("2026-03-29", days)
        self.assertEqual(len(days["2026-03-29"].hours), 23)

    def test_incomplete_day_is_skipped(self):
        start = utc("2026-12-07T23:00:00")
        raw = [prices.RawPrice(1.0, start + timedelta(hours=i)) for i in range(12)]
        self.assertEqual(prices.spot_days(raw), {})

    def test_decode_spot_reads_both_areas_in_kr_per_kwh(self):
        payload = {
            "records": [
                {"TimeUTC": "2026-12-07T23:00:00", "PriceArea": "DK1", "DayAheadPriceDKK": 812.5},
                {"TimeUTC": "2026-12-07T23:00:00", "PriceArea": "DK2", "DayAheadPriceDKK": 900.0},
                {"TimeUTC": "2026-12-07T23:15:00", "PriceArea": "DK2", "DayAheadPriceDKK": None},
                {"TimeUTC": "2026-12-07T23:00:00", "PriceArea": "SE4", "DayAheadPriceDKK": 1.0},
            ]
        }
        decoded = prices.decode_spot(payload)
        self.assertEqual(set(decoded), {"DK1", "DK2"})
        self.assertAlmostEqual(decoded["DK1"][0].dkk_per_kwh, 0.8125)
        self.assertEqual(decoded["DK2"][0].start, utc("2026-12-07T23:00:00"))
        self.assertEqual(len(decoded["DK2"]), 1)


class TariffTests(unittest.TestCase):
    def test_all_parts_are_added_and_missing_one_gives_nothing(self):
        records = energinet() + [charge(RADIUS.gln, "DT_C_01", "2026-10-01T00:00:00", None, *([0.2] * 17 + [0.6] * 4 + [0.2] * 3))]
        tariffs = prices.Tariffs(RADIUS, records)
        self.assertAlmostEqual(tariffs.charge(utc("2026-12-08T05:00:00")), 0.36)  # kl. 06
        self.assertAlmostEqual(tariffs.charge(utc("2026-12-08T17:00:00")), 0.76)  # kl. 18
        self.assertIsNone(prices.Tariffs(RADIUS, energinet()).charge(utc("2026-12-08T05:00:00")))

    def test_one_price_for_the_whole_day_and_the_newest_valid_record_wins(self):
        records = energinet() + [
            charge(RADIUS.gln, "DT_C_01", "2026-01-01T00:00:00", "2026-10-01T00:00:00", 0.9),
            charge(RADIUS.gln, "DT_C_01", "2026-10-01T00:00:00", None, 0.3),
        ]
        tariffs = prices.Tariffs(RADIUS, records)
        self.assertAlmostEqual(tariffs.charge(utc("2026-12-08T12:00:00")), 0.46)
        self.assertAlmostEqual(tariffs.charge(utc("2026-09-30T12:00:00")), 1.06)

    def test_discount_is_added_only_when_it_applies(self):
        base = energinet() + [charge(CERIUS.gln, "30TR_C_ET", "2026-01-01T00:00:00", None, 0.4)]
        discount = charge(CERIUS.gln, "30RE_C_ET", "2026-04-01T00:00:00", "2026-10-01T00:00:00", -0.1)
        tariffs = prices.Tariffs(CERIUS, base + [discount])
        self.assertAlmostEqual(tariffs.charge(utc("2026-06-01T10:00:00")), 0.46)
        self.assertAlmostEqual(tariffs.charge(utc("2026-12-01T10:00:00")), 0.56)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.today = day_of("2026-12-07T23:00:00", [1.0 + i / 10 for i in range(24)])
        self.tomorrow = day_of("2026-12-08T23:00:00", [0.5] * 24)
        records = energinet() + [charge(RADIUS.gln, "DT_C_01", "2026-10-01T00:00:00", None, 0.2)]
        self.tariffs = prices.Tariffs(RADIUS, records)

    def test_fees_are_added_with_vat(self):
        snapshot = prices.Snapshot(self.today, self.tomorrow, self.tariffs)
        self.assertTrue(snapshot.includes_fees)
        hour, level = snapshot.at(utc("2026-12-08T00:30:00"))  # kl. 01.30
        self.assertAlmostEqual(hour.price, 1.1 * 1.25 + 0.36 * 1.25)
        self.assertAlmostEqual(hour.fees, 0.36 * 1.25)
        self.assertEqual(level, prices.Level.GREEN)

    def test_tomorrow_without_tariffs_is_left_out(self):
        records = energinet() + [charge(RADIUS.gln, "DT_C_01", "2026-10-01T00:00:00", "2026-12-09T00:00:00", 0.2)]
        snapshot = prices.Snapshot(self.today, self.tomorrow, prices.Tariffs(RADIUS, records))
        self.assertTrue(snapshot.includes_fees)
        self.assertIsNone(snapshot.tomorrow)

    def test_without_tariffs_the_spot_price_is_shown(self):
        snapshot = prices.Snapshot(self.today, self.tomorrow, prices.Tariffs(RADIUS, energinet()))
        self.assertFalse(snapshot.includes_fees)
        self.assertAlmostEqual(snapshot.at(utc("2026-12-08T00:30:00"))[0].price, 1.1 * 1.25)

    def test_dial_shows_the_next_24_hours(self):
        snapshot = prices.Snapshot(self.today, self.tomorrow, None)
        now = utc("2026-12-08T13:30:00")  # kl. 14.30
        slots = snapshot.dial_slots(now)
        self.assertEqual(len(slots), 24)
        self.assertEqual([slot.hour.hour for slot in slots][:3], [14, 15, 16])
        self.assertEqual(prices.day_name(slots[-1].hour.start), "2026-12-09")
        self.assertFalse(any(slot.is_past for slot in slots))
        cheapest = snapshot.cheapest_ahead(now)
        self.assertEqual(prices.day_name(cheapest.hour.start), "2026-12-09")

    def test_dial_keeps_past_hours_until_tomorrow_is_known(self):
        snapshot = prices.Snapshot(self.today, None, None)
        now = utc("2026-12-08T09:30:00")  # kl. 10.30
        slots = snapshot.dial_slots(now)
        self.assertEqual(len(slots), 24)
        self.assertEqual(sum(slot.is_past for slot in slots), 10)
        self.assertEqual(snapshot.cheapest_ahead(now).hour.hour, 10)


class PlannerTests(unittest.TestCase):
    """Som appens Plan.best: billigste sammenhængende timer med start inden for det næste døgn."""

    WASHER = prices.Appliance("washer", 2, 0.8)
    EV = prices.Appliance("ev", 4, 40.0)

    def hours(self, values: list[float], start: str = "2026-12-07T23:00:00") -> list:
        """Timepriser inkl. moms fra kl. 00 dansk tid."""
        first = utc(start)
        return [prices.HourPrice(first + timedelta(hours=i), value) for i, value in enumerate(values)]

    def test_cheapest_window_tomorrow_and_the_saving(self):
        values = [3.0] * 24 + [2.0, 2.0, 2.0, 0.5, 0.7, 2.0] + [2.5] * 18
        now = utc("2026-12-08T13:30:00")  # kl. 14.30
        plan = prices.best_plan(self.WASHER, self.hours(values), now)
        self.assertEqual(plan.start, utc("2026-12-09T02:00:00"))  # kl. 03 i morgen
        self.assertEqual(plan.end, utc("2026-12-09T04:00:00"))
        self.assertAlmostEqual(plan.cost, 0.6 * 0.8)
        self.assertAlmostEqual(plan.cost_now, 3.0 * 0.8)
        self.assertAlmostEqual(plan.saving, 2.4 * 0.8)
        self.assertFalse(plan.is_best_now)

    def test_starting_now_is_best_when_prices_only_rise(self):
        values = [1.0 + i / 10 for i in range(24)]
        plan = prices.best_plan(self.WASHER, self.hours(values), utc("2026-12-08T05:20:00"))
        self.assertEqual(plan.start, utc("2026-12-08T05:00:00"))  # den aktuelle time
        self.assertTrue(plan.is_best_now)
        self.assertEqual(plan.saving, 0.0)

    def test_a_tiny_saving_is_not_worth_waiting_for(self):
        values = [1.0, 1.0, 0.99, 0.99] + [2.0] * 20
        plan = prices.best_plan(self.WASHER, self.hours(values), utc("2026-12-07T23:10:00"))
        self.assertAlmostEqual(plan.saving, 0.008)
        self.assertTrue(plan.is_best_now)

    def test_start_must_be_within_24_hours_of_the_current_hour(self):
        values = [2.0] * 23 + [1.5] + [0.1] * 24
        now = utc("2026-12-07T23:30:00")  # kl. 00.30
        plan = prices.best_plan(prices.Appliance("x", 1, 1.0), self.hours(values), now)
        self.assertEqual(plan.start, utc("2026-12-08T22:00:00"))  # kl. 23, ikke de billigere timer et døgn ude

    def test_not_enough_hours_left_and_gaps_are_skipped(self):
        today = self.hours([1.0] * 24)
        self.assertIsNone(prices.best_plan(self.EV, today, utc("2026-12-08T20:30:00")))  # kl. 21.30, 3 timer tilbage
        # Kl. 10 mangler. Vinduer hen over hullet springes over, selv om de er billigst.
        values = [1.0] * 24
        values[9] = values[11] = values[12] = values[13] = 0.1
        hours = self.hours(values)
        gap = hours[:10] + hours[11:]
        plan = prices.best_plan(self.EV, gap, utc("2026-12-07T23:30:00"))
        self.assertEqual(plan.start, utc("2026-12-08T10:00:00"))  # kl. 11
        # Har allerede det første vindue et hul, gives der op, som i appen.
        self.assertIsNone(prices.best_plan(self.EV, gap, utc("2026-12-08T07:30:00")))

    def test_plan_for_uses_both_days_of_the_snapshot(self):
        today = day_of("2026-12-07T23:00:00", [2.0] * 24)
        tomorrow = day_of("2026-12-08T23:00:00", [2.0, 0.2, 0.2] + [2.0] * 21)
        snapshot = prices.Snapshot(today, tomorrow, None)
        plan = prices.plan_for(snapshot, self.WASHER, utc("2026-12-08T15:00:00"))
        self.assertEqual(plan.start, utc("2026-12-09T00:00:00"))  # kl. 01 i morgen
        self.assertTrue(prices.APPLIANCES[1].is_estimate)
        self.assertFalse(prices.Appliance("washer", 3, 0.8).is_estimate)


if __name__ == "__main__":
    unittest.main()
