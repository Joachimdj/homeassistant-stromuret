# Strømuret til Home Assistant

Strømuret-appen i Home Assistant: det næste døgn som et 24-timers ur med én søjle pr. time, den billigste
time, og hvornår det er billigst at starte opvask, vask, tørretumbler og elbil.
Søjlens længde er prisen, farven er niveauet (grøn billig, gul middel, rød dyr), og viseren peger på nu.

<p>
  <img src="docs/kort-lys.png" width="380" alt="Strømuret-kortet i lyst tema: billigste time, uret med dagens priser, farvernes betydning og planlæggeren med opvask, vask, tørretumbler og elbil">
  <img src="docs/kort-moerk.png" width="380" alt="Det samme kort i mørkt tema, hvor vasken er valgt: dens timer kl. 22–24 er fremhævet på uret, og regnestykket står under listen">
</p>

Integrationen henter selv priserne fra Energi Data Service og lægger netselskabets tarif, Energinets tariffer,
elafgift og moms til, præcis som Strømuret-appen (samme beregning, oversat fra appens kode).
Elselskabets eget tillæg og abonnementer er ikke med.

## Installation

**Med HACS:** HACS → menuen øverst til højre → **Brugerdefinerede repositories** → indsæt
`https://github.com/Joachimdj/homeassistant-stromuret` med typen **Integration**. Find **Strømuret** i HACS,
installér og genstart Home Assistant.

**Uden HACS:** kopiér mappen `custom_components/stroemuret` til `custom_components` i din Home Assistant-konfiguration
(samme mappe som `configuration.yaml`), og genstart Home Assistant.

Gå derefter til **Indstillinger → Enheder og tjenester → Tilføj integration → Strømuret**, og vælg dit netselskab
(det står på elregningen). Vælg "Kun spotpris", hvis du kun vil se markedsprisen.

<img src="docs/opsaetning.png" width="440" alt="Opsætningen: vælg dit netselskab">

Kræver Home Assistant 2025.2 eller nyere, og 2026.3 for at vise Strømurets ikon. Integrationen har ingen
afhængigheder ud over Home Assistant selv.

**Dine egne apparater:** tandhjulet ved Strømuret under **Indstillinger → Enheder og tjenester** åbner
apparaterne i planlæggeren. Ret varighed (hele timer) og forbrug pr. kørsel til dine egne, eller slå et apparat fra.
Indtil da regnes med appens skøn:

| Apparat | Varighed | Forbrug |
|---|---|---|
| Opvask | 2 t | 1 kWh |
| Vask | 2 t | 0,8 kWh |
| Tørretumbler | 2 t | 2 kWh |
| Elbil | 4 t | 40 kWh |

<img src="docs/apparater.png" width="360" alt="Indstillingerne: varighed og forbrug for hvert apparat, og om det vises i planlæggeren">

## Kortet

Kortet følger med integrationen og indlæses automatisk, så det skal ikke tilføjes som ressource.
Har du lige sat integrationen op, så genindlæs siden først (i Home Assistant-appen: træk ned), for browseren
henter først kortet, når siden indlæses.
Vælg **Tilføj kort** i et dashboard og søg efter **Strømuret**, eller skriv det i YAML:

```yaml
type: custom:stroemuret-dial-card
entity: sensor.stromuret_radius_elpris   # valgfri: kortet finder selv Strømurets elpris-sensor
title: Elpris                             # valgfri
show_cheapest: true                       # billigste time øverst
show_dial: true                           # uret
show_legend: true                         # farvernes betydning under uret
show_planner: true                        # "Hvornår skal du tænde?"
```

Alle dele er slået til, som i appen. Slå dem fra i kortets indstillinger, fx et kort med kun uret
og et andet med kun planlæggeren.

<img src="docs/kun-uret.png" width="200" alt="Et lille kort med kun uret">

- **Billigste time** er den billigste time på uret, der ikke er gået: i dag, eller i morgen, når priserne er ude.
- **Hvornår skal du tænde?** viser for hvert apparat den billigste sammenhængende start inden for det næste
  døgn, og hvad du sparer i forhold til at starte nu. Under 5 øre i forskel står der "Billigst nu".
  Tryk på et apparat for at se dets timer på uret og en forklaring af regnestykket. Tryk igen for at fjerne dem.
- Tryk på en søjle for at se timens pris. Et tryk midt på uret går tilbage til nu, og efter et minut gør det det selv.
- Med mus vises timen, man holder over. Med tastatur skifter piletasterne time, og Escape går tilbage til nu.
- Kortet følger dashboardets lyse eller mørke tema og taler dansk, når Home Assistant er sat til dansk.
- Det virker også med sensorer fra andre elpris-integrationer, der har `raw_today` og `raw_tomorrow`
  (fx Energi Data Service fra HACS eller Nord Pool). Niveauerne regnes så ud på kortet, som i appen.

## Sensorer

Navnene følger Home Assistants sprog. På dansk hedder de fx:

<img src="docs/sensorer.png" width="400" alt="Sensorerne i et entities-kort: elpris, prisniveau, billigste time og bedste start for hvert apparat">

| Sensor | Værdi |
|---|---|
| `sensor.stromuret_radius_elpris` | Prisen lige nu i DKK/kWh. Egenskaber: `level`, `fees`, `includes_fees`, `cheapest_ahead_start`, `cheapest_ahead_price` og `prices` (alle kendte timer i dag og i morgen, med niveau) |
| `sensor.stromuret_radius_prisniveau` | `green`, `yellow` eller `red` (vises som Billig, Middel, Dyr) |
| `sensor.stromuret_radius_billigste_time` | Starten på den billigste time det næste døgn |
| `sensor.stromuret_radius_opvask_bedste_start` | Billigste tidspunkt at starte opvasken. Egenskaber: `end`, `cost` (kr for kørslen), `cost_now`, `saving`, `best_now`, `duration_hours`, `kwh`, `estimate` |
| `sensor.stromuret_radius_vask_bedste_start` | Det samme for vaskemaskinen |
| `sensor.stromuret_radius_torretumbler_bedste_start` | Det samme for tørretumbleren |
| `sensor.stromuret_radius_elbil_bedste_start` | Det samme for elbilen |

Niveauerne er de samme som i appen: den billigste tredjedel af dagens prisspænd er grøn, den dyreste rød.
Er forskellen på dagens laveste og højeste pris under 10 øre, er alle timer gule.

Planen regnes igen hver hele time og når morgendagens priser kommer, så tidspunktet kan flytte sig.

Eksempel: start vaskemaskinen på det billigste tidspunkt. Sensoren kan bruges direkte som tidspunkt.

```yaml
automation:
  - alias: Vask til billigste tid
    triggers:
      - trigger: time
        at: sensor.stromuret_radius_vask_bedste_start
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.vaskemaskine
```

Eller tænd, når strømmen bliver billig:

```yaml
automation:
  - alias: Opvask i billige timer
    triggers:
      - trigger: state
        entity_id: sensor.stromuret_radius_prisniveau
        to: green
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.opvaskemaskine
```

## Sådan henter den

Spotpriserne (datasættet DayAheadPrices) hentes for begge prisområder i ét kald og deles af alle opsætninger.
Der spørges kun, når noget mangler: dagens priser, eller fra kl. 12 morgendagens (de kommer omkring kl. 13).
Tarifferne (DatahubPricelist) hentes højst to gange i døgnet. Energi Data Service tillader cirka ét kald
i minuttet, og beder tjenesten om en pause, venter integrationen. Sensorerne skifter værdi lige efter hver hele time.

Data: Energi Data Service (Energinet), CC BY 4.0. Priserne er vejledende; det er elregningen, der gælder.

## Udvikling

```bash
python3 -m unittest discover tests       # prisberegningen, uden Home Assistant
```

Netselskaberne i `companies.py` laves af `tools/generate_companies.py` ud fra Strømuret-appens liste, så de to
altid er ens. Scriptet kræver appens kildekode, som ikke er offentlig; ret derfor ikke `companies.py` i hånden.

Ikonet i `custom_components/stroemuret/brand/` laves af `tools/make_brand.py` ud fra appens ikon (også fra appens
kildekode). Home Assistant bruger det i stedet for et ikon fra sit fælles brands-repository.

**Kortet uden Home Assistant:** `python3 dev/make_preview_data.py` henter dagens priser for Radius,
og `dev/preview.html` viser kortet i lys, mørk, dansk, engelsk og flere størrelser
(server repoet med fx `python3 -m http.server 8765` og åbn http://localhost:8765/dev/preview.html).

**En rigtig Home Assistant i Docker** (på port 8124, så den ikke rammer en, der allerede kører):

```bash
docker run -d --name stroemuret-ha -p 127.0.0.1:8124:8123 -e TZ=Europe/Copenhagen \
  -v "$PWD/dev/ha-config:/config" \
  -v "$PWD/custom_components:/config/custom_components" \
  ghcr.io/home-assistant/home-assistant:stable
```

```bash
python3 dev/onboard.py
```

Scriptet opretter en testbruger, springer velkomsten over og sætter Strømuret op for Radius. Åbn derefter
http://127.0.0.1:8124/stroemuret-test (testinstansen logger automatisk ind fra denne maskine). Efter ændringer i
Python-koden: `docker restart stroemuret-ha`. Efter ændringer i kortet: genindlæs siden.

**Skærmbillederne** i `docs/` tages fra testinstansen med `python3 dev/screenshots.py` (kræver Chrome og Python-pakken
websockets). Scriptet styrer Chrome uden vindue, i dobbelt opløsning og på dansk. Tag dem om eftermiddagen,
når morgendagens priser er ude, så viser uret hele det næste døgn.

## Licens

Koden er udgivet under MIT-licensen (se `LICENSE`). Prisdata: Energi Data Service (Energinet), CC BY 4.0.
