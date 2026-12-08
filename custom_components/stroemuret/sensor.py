"""Sensorerne: prisen lige nu, niveauet (billig, middel, dyr), den billigste time det næste døgn,
og for hvert apparat i planlæggeren det billigste tidspunkt at starte.

Elpris-sensoren har alle timer i dag og i morgen i egenskaben `prices` og apparaterne i `appliances`.
Dem bruger urkortet.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION, DOMAIN, appliance_settings
from .coordinator import StroemuretConfigEntry, StroemuretCoordinator
from .prices import DK, Appliance, Level, Snapshot, plan_for

PRICE_UNIT = "DKK/kWh"


def _iso(moment: datetime) -> str:
    return moment.astimezone(DK).isoformat()


def _price_value(snapshot: Snapshot, now: datetime) -> StateType:
    current = snapshot.at(now)
    return round(current[0].price, 4) if current else None


def _price_attributes(snapshot: Snapshot, now: datetime, coordinator: StroemuretCoordinator) -> dict[str, Any]:
    current = snapshot.at(now)
    cheapest = snapshot.cheapest_ahead(now)
    return {
        "level": current[1].value if current else None,
        "includes_fees": snapshot.includes_fees,
        "fees": round(current[0].fees, 4) if current else None,
        "area": coordinator.area,
        "grid_company": coordinator.company.name if coordinator.company else None,
        "cheapest_ahead_start": _iso(cheapest.hour.start) if cheapest else None,
        "cheapest_ahead_price": round(cheapest.hour.price, 4) if cheapest else None,
        # Planlæggerens apparater med brugerens egne tal, til urkortet.
        "appliances": [
            {"id": appliance.id, "hours": appliance.hours, "kwh": appliance.kwh, "estimate": appliance.is_estimate}
            for appliance in coordinator.appliances
        ],
        # Alle kendte timer, til urkortet og egne skabeloner.
        "prices": [
            {"start": _iso(hour.start), "price": round(hour.price, 4), "fees": round(hour.fees, 4), "level": level.value}
            for hour, level in snapshot.hours()
        ],
    }


def _level_value(snapshot: Snapshot, now: datetime) -> StateType:
    current = snapshot.at(now)
    return current[1].value if current else None


def _cheapest_value(snapshot: Snapshot, now: datetime) -> datetime | None:
    cheapest = snapshot.cheapest_ahead(now)
    return cheapest.hour.start if cheapest else None


def _cheapest_attributes(snapshot: Snapshot, now: datetime, coordinator: StroemuretCoordinator) -> dict[str, Any]:
    cheapest = snapshot.cheapest_ahead(now)
    return {
        "price": round(cheapest.hour.price, 4) if cheapest else None,
        "end": _iso(cheapest.hour.end) if cheapest else None,
    }


@dataclass(frozen=True, kw_only=True)
class StroemuretSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Snapshot, datetime], StateType | datetime]
    attributes_fn: Callable[[Snapshot, datetime, StroemuretCoordinator], dict[str, Any]] | None = None


SENSORS: tuple[StroemuretSensorDescription, ...] = (
    StroemuretSensorDescription(
        key="price",
        translation_key="price",
        native_unit_of_measurement=PRICE_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=_price_value,
        attributes_fn=_price_attributes,
    ),
    StroemuretSensorDescription(
        key="level",
        translation_key="level",
        device_class=SensorDeviceClass.ENUM,
        options=[level.value for level in Level],
        value_fn=_level_value,
    ),
    StroemuretSensorDescription(
        key="cheapest_hour",
        translation_key="cheapest_hour",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_cheapest_value,
        attributes_fn=_cheapest_attributes,
    ),
)


def _plan_description(appliance: Appliance) -> StroemuretSensorDescription:
    """Bedste start for ét apparat. Kan bruges direkte som tidspunkt i en automatisering."""

    def value(snapshot: Snapshot, now: datetime) -> datetime | None:
        plan = plan_for(snapshot, appliance, now)
        return plan.start if plan else None

    def attributes(snapshot: Snapshot, now: datetime, coordinator: StroemuretCoordinator) -> dict[str, Any]:
        plan = plan_for(snapshot, appliance, now)
        return {
            "end": _iso(plan.end) if plan else None,
            "cost": round(plan.cost, 2) if plan else None,
            "cost_now": round(plan.cost_now, 2) if plan else None,
            "saving": round(plan.saving, 2) if plan else None,
            "best_now": plan.is_best_now if plan else None,
            "duration_hours": appliance.hours,
            "kwh": appliance.kwh,
            "estimate": appliance.is_estimate,
        }

    return StroemuretSensorDescription(
        key=f"best_start_{appliance.id}",
        translation_key=f"best_start_{appliance.id}",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=value,
        attributes_fn=attributes,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: StroemuretConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    descriptions = [*SENSORS, *(_plan_description(appliance) for appliance in coordinator.appliances)]
    async_add_entities(StroemuretSensor(coordinator, description) for description in descriptions)

    # Apparater, der er slået fra, fjernes, så der ikke står sensorer tilbage uden værdi.
    registry = er.async_get(hass)
    for appliance, shown in appliance_settings(entry.options):
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{coordinator.key}-best_start_{appliance.id}")
        if not shown and entity_id is not None:
            registry.async_remove(entity_id)


class StroemuretSensor(CoordinatorEntity[StroemuretCoordinator], SensorEntity):
    entity_description: StroemuretSensorDescription
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    # Timelisten er stor og ændrer sig kun to gange i døgnet, så den gemmes ikke i historikken.
    _unrecorded_attributes = frozenset({"prices", "appliances"})

    def __init__(self, coordinator: StroemuretCoordinator, description: StroemuretSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.key}-{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.key)},
            name=coordinator.config_entry.title,
            manufacturer="Energinet (Energi Data Service)",
            model=coordinator.company.name if coordinator.company else f"Spotpris {coordinator.area}",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://www.energidataservice.dk",
        )

    @property
    def native_value(self) -> StateType | datetime:
        return self.entity_description.value_fn(self.coordinator.data, dt_util.utcnow())

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.data, dt_util.utcnow(), self.coordinator)
