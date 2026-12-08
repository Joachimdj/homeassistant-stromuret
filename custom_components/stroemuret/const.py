"""Faste værdier for Strømuret-integrationen."""

from __future__ import annotations

from datetime import timedelta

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
