#!/usr/bin/env python3
"""Laver integrationens ikon og logo ud fra Strømuret-appens ikon, så Home Assistant viser det samme som telefonen.

Home Assistant (fra 2026.3) læser brand/ i integrationen:
  icon.png 256 × 256, icon@2x.png 512 × 512, og logo.png / logo@2x.png i samme størrelser.
Uden logo bruger Home Assistant ikonet, men logo@2x falder tilbage til det lille icon.png, så alle fire laves.

Ikonet får runde hjørner på gennemsigtig baggrund, som appen ser ud på telefonen, og passer i lyst og mørkt tema.
Appens repository (StroemUret, privat) skal ligge ved siden af dette, eller angives som argument.
Kør:  python3 tools/make_brand.py [sti/til/StroemUret]
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
APP = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else ROOT.parent / "StroemUret"
SOURCE = APP / "StroemUret/Assets.xcassets/AppIcon.appiconset/AppIcon.png"
OUT = ROOT / "custom_components/stroemuret/brand"

# Hjørnerne svarer omtrent til et app-ikon på iPhone.
CORNER = 0.2237

if not SOURCE.exists():
    sys.exit(f"Fandt ikke appens ikon i {SOURCE}. Angiv stien til StroemUret.")

source = Image.open(SOURCE).convert("RGBA")
OUT.mkdir(parents=True, exist_ok=True)
for size, names in [(256, ("icon.png", "logo.png")), (512, ("icon@2x.png", "logo@2x.png"))]:
    # Masken tegnes fire gange større og skaleres ned, så kanterne bliver bløde.
    big = size * 4
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=round(big * CORNER), fill=255)
    icon = source.resize((size, size), Image.Resampling.LANCZOS)
    icon.putalpha(mask.resize((size, size), Image.Resampling.LANCZOS))
    for name in names:
        icon.save(OUT / name, optimize=True)
        print(f"{(OUT / name).relative_to(ROOT)}  {size} × {size}  {(OUT / name).stat().st_size // 1024} kB")
