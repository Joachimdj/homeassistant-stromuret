"""Faste værdier for Strømuret-integrationen."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from .prices import APPLIANCES, HOUR_RANGE, KWH_RANGE, Appliance

DOMAIN = "stroemuret"

# Valget i opsætningen: et netselskabs GLN-nummer, eller "spot-DK1"/"spot-DK2" for kun spotprisen.
CONF_COMPANY = "company"
SPOT_ONLY_PREFIX = "spot-"

ATTRIBUTION = "Data fra Energi Data Service (Energinet), CC BY 4.0"

# Urkortet ligger i integrationen og indlæses automatisk i alle dashboards.
CARD_FILE = "stroemuret-dial-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"

# Hvor tit der kigges efter nye priser. Der spørges kun Energi Data Service, når noget mangler.
UPDATE_INTERVAL = timedelta(minutes=10)

# Tariffer ændrer sig sjældent, så de hentes højst to gange i døgnet.
TARIFF_MAXIMUM_AGE = timedelta(hours=12)

# Planlæggerens apparater gemmes i integrationens indstillinger som {"washer": {"shown", "hours", "kwh"}, ...}.
CONF_APPLIANCES = "appliances"


def appliance_settings(options: Mapping[str, Any]) -> list[tuple[Appliance, bool]]:
    """Alle apparater med brugerens egne tal, og om de vises. Ukendte og urimelige værdier rettes ind."""
    saved = options.get(CONF_APPLIANCES) or {}
    result = []
    for estimate in APPLIANCES:
        own = saved.get(estimate.id) or {}
        try:
            hours = min(max(int(own.get("hours", estimate.hours)), HOUR_RANGE[0]), HOUR_RANGE[1])
            kwh = min(max(float(own.get("kwh", estimate.kwh)), KWH_RANGE[0]), KWH_RANGE[1])
        except (TypeError, ValueError):
            hours, kwh = estimate.hours, estimate.kwh
        result.append((Appliance(estimate.id, hours, round(kwh, 2)), bool(own.get("shown", True))))
    return result


def shown_appliances(options: Mapping[str, Any]) -> list[Appliance]:
    return [appliance for appliance, shown in appliance_settings(options) if shown]
