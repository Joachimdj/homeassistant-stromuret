#!/usr/bin/env python3
"""Laver netselskabslisten ud fra Strømuret-appens kilder, så integrationen og appen altid siger det samme.

  - Shared/Models/GridCompany.swift  -> custom_components/stroemuret/companies.py
  - Shared/Localizable.xcstrings     -> områdenavnene på dansk og engelsk

Appens repository (StroemUret, privat) skal ligge ved siden af dette, eller angives som argument.
Kør:  python3 tools/generate_companies.py [sti/til/StroemUret]
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else ROOT.parent / "StroemUret"
OUT = ROOT / "custom_components/stroemuret/companies.py"

if not (APP / "Shared/Models/GridCompany.swift").exists():
    sys.exit(f"Fandt ikke appens kilder i {APP}. Angiv stien til StroemUret.")
catalog = json.loads((APP / "Shared/Localizable.xcstrings").read_text())["strings"]
swift = (APP / "Shared/Models/GridCompany.swift").read_text()

pattern = re.compile(
    r'\.init\(name: "([^"]+)", region: (?:String\(localized: "([^"]*)"\)|"([^"]*)"), area: \.(west|east), '
    r'gln: "(\d+)", tariffCodes: \[([^\]]*)\](?:, discountCode: "([^"]*)")?\)'
)


def english(danish: str) -> str:
    entry = catalog.get(danish)
    if entry is None:
        sys.exit(f"Findes ikke i kataloget: {danish!r}")
    return entry.get("localizations", {}).get("en", {}).get("stringUnit", {}).get("value", danish)


lines = []
for match in pattern.finditer(swift):
    name, localized_region, plain_region, area, gln, codes, discount = match.groups()
    region = localized_region or plain_region or ""
    region_en = english(region) if localized_region else region
    code_list = [code.strip().strip('"') for code in codes.split(",") if code.strip()]
    lines.append(
        f"    GridCompany({name!r}, {region!r}, {region_en!r}, {('DK1' if area == 'west' else 'DK2')!r}, "
        f"{gln!r}, {tuple(code_list)!r}, {discount!r}),"
    )

if len(lines) != swift.count(".init(name:"):
    sys.exit(f"Fandt {len(lines)} netselskaber, men filen har {swift.count('.init(name:')}")

OUT.write_text(
    '"""Netselskaberne og deres tarifkoder.\n\n'
    "Lavet af tools/generate_companies.py ud fra Strømuret-appens liste (GridCompany.swift). Ret listen dér.\n"
    '"""\n\n'
    "from __future__ import annotations\n\n"
    "from dataclasses import dataclass\n\n\n"
    "@dataclass(frozen=True)\n"
    "class GridCompany:\n"
    '    """Et netselskab og de tarifkoder, dets husstandskunder afregnes efter."""\n\n'
    "    name: str\n"
    "    region_da: str\n"
    "    region_en: str\n"
    '    area: str  # "DK1" (Vestdanmark) eller "DK2" (Østdanmark)\n'
    "    gln: str  # netselskabets nummer i Energinets DataHub\n"
    "    tariff_codes: tuple[str, ...]  # nettarif C til husstande; alle skal findes og lægges sammen\n"
    "    discount_code: str | None  # eventuel rabat (negativ tarif), som kun gælder i perioder\n\n"
    "    @property\n"
    "    def id(self) -> str:\n"
    "        return self.gln\n\n"
    "    def label(self, danish: bool) -> str:\n"
    "        region = self.region_da if danish else self.region_en\n"
    '        return f"{self.name} – {region}" if region else self.name\n\n\n'
    "GRID_COMPANIES: tuple[GridCompany, ...] = (\n" + "\n".join(lines) + "\n)\n\n\n"
    "def company_with_id(company_id: str | None) -> GridCompany | None:\n"
    "    return next((company for company in GRID_COMPANIES if company.id == company_id), None)\n"
)
print(f"{len(lines)} netselskaber -> {OUT.relative_to(ROOT)}")
