/**
 * Strømuret som Lovelace-kort: det næste døgn som et 24-timers ur.
 *
 * Midnat står øverst, og viseren peger på nu. Rundt om urskiven står én søjle pr. time:
 * længden er prisen, farven er niveauet (grøn billig, gul middel, rød dyr).
 * Tegningen følger Android-appens ui/PriceDial.kt, så kortet og appen ser ens ud.
 *
 *   type: custom:stroemuret-dial-card
 *   entity: sensor.stromuret_radius_elpris   # valgfri: findes ellers selv
 *   title: Elpris                             # valgfri
 *
 * Virker med Strømuret-integrationens elpris-sensor (egenskaben `prices`) og med sensorer,
 * der har `raw_today` og `raw_tomorrow` som Energi Data Service- og Nord Pool-integrationerne.
 */

const CARD_VERSION = "1.0.0";
const ZONE = "Europe/Copenhagen";
const HOUR_MS = 3600 * 1000;
const LEVELS = ["green", "yellow", "red"];

// Geometrien i viewBox-enheder: urskiven er 400 × 400.
const SIZE = 400;
const C = SIZE / 2;
/** Yderst er der plads til ugedagene ved midnat. */
const OUTER = C - 18;
/** Søjlernes nulpunkt. */
const INNER = OUTER * 0.66;
/** Herfra og ud rammer et tryk en time. Et tryk i midten går tilbage til nu. */
const TOUCH = INNER - 24;
/** Urskivens kant, lige inden for søjlerne. */
const FACE = INNER - 5;
const BAR = Math.max(5, ((2 * Math.PI * INNER) / 24) * 0.56);
const NUMERAL_INSET = 15;
/** Viseren stopper lige før tallene, så den aldrig dækker dem. */
const HAND = FACE - NUMERAL_INSET - 15;

const PILL = { price: SIZE * 0.066, unit: SIZE * 0.03, badge: SIZE * 0.058, padX: SIZE * 0.032, padY: SIZE * 0.011, gap: SIZE * 0.014 };

// Statusfarverne er kontrolleret for farveblindhed i lys og mørk. Niveauet vises også med søjlelængde og symbol.
const LEVEL_COLOR = {
  green: { light: "#00A08A", dark: "#00A391" },
  yellow: { light: "#D98A00", dark: "#C98500" },
  red: { light: "#C0392B", dark: "#C0392B" },
};
const LEVEL_FOREGROUND = { green: "#FFFFFF", yellow: "#14100A", red: "#FFFFFF" };

const TEXTS = {
  da: {
    locale: "da-DK",
    now: "Lige nu",
    earlier: "Tidligere kl. %s",
    today: "I dag kl. %s",
    tomorrow: "I morgen kl. %s",
    level: { green: "Billig", yellow: "Middel", red: "Dyr" },
    dial: "Ur med elpriser det næste døgn",
    spoken: "%1, %2 kroner, %3",
    keys: "Piletasterne skifter time, Escape går tilbage til nu.",
    noEntity: "Vælg en elpris-sensor i kortets indstillinger.",
    missing: "Sensoren %s findes ikke.",
    noPrices: "Ingen priser lige nu.",
    kr: "kr/kWh",
  },
  en: {
    locale: "en-GB",
    now: "Right now",
    earlier: "Earlier %s",
    today: "Today %s",
    tomorrow: "Tomorrow %s",
    level: { green: "Cheap", yellow: "Average", red: "Expensive" },
    dial: "Clock with electricity prices for the next 24 hours",
    spoken: "%1, %2 kroner, %3",
    keys: "Arrow keys change the hour, Escape goes back to now.",
    noEntity: "Choose an electricity price sensor in the card settings.",
    missing: "The sensor %s does not exist.",
    noPrices: "No prices right now.",
    kr: "DKK/kWh",
  },
};

// --- Tid i dansk tid ---------------------------------------------------------------------

const PARTS = new Intl.DateTimeFormat("en-CA", {
  timeZone: ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** Dato ("2026-12-08"), time og minut i dansk tid. */
function danish(ms) {
  const parts = {};
  for (const part of PARTS.formatToParts(ms)) parts[part.type] = part.value;
  return { day: `${parts.year}-${parts.month}-${parts.day}`, hour: Number(parts.hour) % 24, minute: Number(parts.minute) };
}

const pad = (n) => String(n).padStart(2, "0");

// --- Priser ------------------------------------------------------------------------------

/**
 * Timerne fra sensoren, samlet til hele timer (kvarterspriser bliver til timens gennemsnit).
 * Mangler niveauerne, regnes de ud som i appen: den billigste tredjedel af dagens spænd er grøn, den dyreste rød.
 */
function readHours(stateObj) {
  const a = stateObj.attributes || {};
  let items;
  if (Array.isArray(a.prices)) items = a.prices;
  else if (Array.isArray(a.raw_today)) items = [...a.raw_today, ...(Array.isArray(a.raw_tomorrow) ? a.raw_tomorrow : [])];
  else return null;

  const buckets = new Map();
  for (const item of items) {
    if (!item || typeof item !== "object") continue;
    const start = Date.parse(item.start ?? item.hour ?? item.time);
    const price = Number(item.price ?? item.value);
    if (!Number.isFinite(start) || item.price === null || item.value === null || !Number.isFinite(price)) continue;
    const key = Math.floor(start / HOUR_MS);
    const bucket = buckets.get(key) ?? { start: key * HOUR_MS, sum: 0, count: 0, level: item.level };
    bucket.sum += price;
    bucket.count += 1;
    buckets.set(key, bucket);
  }

  const hours = [...buckets.values()]
    .sort((x, y) => x.start - y.start)
    .map((bucket) => {
      const when = danish(bucket.start);
      return {
        start: bucket.start,
        end: bucket.start + HOUR_MS,
        hour: when.hour,
        day: when.day,
        price: bucket.sum / bucket.count,
        level: bucket.count === 1 && LEVELS.includes(bucket.level) ? bucket.level : null,
      };
    });

  if (hours.some((hour) => hour.level === null)) {
    // Priser i øre har et 100 gange større spænd.
    const unit = String(a.unit_of_measurement || "").toLowerCase();
    const minimumSpread = unit.includes("øre") || unit.includes("ore") ? 10 : 0.1;
    const byDay = new Map();
    for (const hour of hours) byDay.set(hour.day, [...(byDay.get(hour.day) ?? []), hour]);
    for (const day of byDay.values()) {
      const low = Math.min(...day.map((hour) => hour.price));
      const high = Math.max(...day.map((hour) => hour.price));
      const spread = high - low;
      for (const hour of day) {
        if (hour.price <= 0) hour.level = "green";
        else if (spread < minimumSpread) hour.level = "yellow";
        else if (hour.price <= low + spread / 3) hour.level = "green";
        else if (hour.price >= high - spread / 3) hour.level = "red";
        else hour.level = "yellow";
      }
    }
  }
  return hours;
}

/** For hvert klokkeslæt den første time, der ikke er gået. Kendes den ikke endnu, står dagens gåede time der. */
function dialSlots(hours, now) {
  const slots = new Map();
  for (const hour of hours) {
    const existing = slots.get(hour.hour);
    if (existing && !existing.isPast) continue;
    slots.set(hour.hour, { ...hour, isPast: hour.end <= now });
  }
  return [...slots.values()].sort((x, y) => x.start - y.start);
}

// --- Tegning -----------------------------------------------------------------------------

const r2 = (n) => Math.round(n * 100) / 100;

function point(clockHours, radius) {
  const radians = ((clockHours * 15 - 90) * Math.PI) / 180;
  return [r2(C + radius * Math.cos(radians)), r2(C + radius * Math.sin(radians))];
}

/** En søjle med runde hjørner yderst, tegnet lodret op fra kl. 0 og drejet på plads. */
function barPath(length, extraWidth = 0) {
  const width = BAR + extraWidth;
  const radius = Math.min(width * 0.42, length / 2);
  const x0 = C - width / 2;
  const x1 = C + width / 2;
  const base = C - INNER;
  const top = base - length;
  return (
    `M${r2(x0)} ${r2(base)}V${r2(top + radius)}A${r2(radius)} ${r2(radius)} 0 0 1 ${r2(x0 + radius)} ${r2(top)}` +
    `H${r2(x1 - radius)}A${r2(radius)} ${r2(radius)} 0 0 1 ${r2(x1)} ${r2(top + radius)}V${r2(base)}Z`
  );
}

/** Symbolet viser niveauet, også uden farver: pil ned er billig, lighedstegn middel, pil op dyr. */
function badge(level, x, y, size, color) {
  const s = size;
  let marks;
  if (level === "yellow") {
    marks = `M${r2(x - 0.19 * s)} ${r2(y - 0.09 * s)}H${r2(x + 0.19 * s)}M${r2(x - 0.19 * s)} ${r2(y + 0.09 * s)}H${r2(x + 0.19 * s)}`;
  } else {
    const d = level === "red" ? -1 : 1;
    marks =
      `M${r2(x)} ${r2(y - d * 0.2 * s)}V${r2(y + d * 0.2 * s)}` +
      `M${r2(x - 0.17 * s)} ${r2(y + d * 0.03 * s)}L${r2(x)} ${r2(y + d * 0.2 * s)}L${r2(x + 0.17 * s)} ${r2(y + d * 0.03 * s)}`;
  }
  return (
    `<circle cx="${r2(x)}" cy="${r2(y)}" r="${r2(s / 2)}" fill="${color}" fill-opacity="0.22"/>` +
    `<path d="${marks}" fill="none" stroke="${color}" stroke-width="${r2(s * 0.11)}" stroke-linecap="round" stroke-linejoin="round"/>`
  );
}

function easeOutBack(t) {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  const x = t - 1;
  return 1 + c3 * x * x * x + c1 * x * x;
}

/** Viseren svinger på plads som en fjeder (dæmpning 0,55), når kortet vises. */
function spring(seconds) {
  const zeta = 0.55;
  const omega = Math.sqrt(50);
  const damped = omega * Math.sqrt(1 - zeta * zeta);
  return 1 - Math.exp(-zeta * omega * seconds) * (Math.cos(damped * seconds) + ((zeta * omega) / damped) * Math.sin(damped * seconds));
}

const escapeHtml = (text) =>
  String(text).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// --- Kortet ------------------------------------------------------------------------------

const STYLE = `
  :host { display: block; height: 100%; }
  [hidden] { display: none !important; }
  ha-card { height: 100%; box-sizing: border-box; padding: 16px; display: flex; flex-direction: column; overflow: hidden; }
  .title { font-size: var(--ha-card-header-font-size, 24px); font-weight: 400; line-height: 1.2; color: var(--ha-card-header-color, var(--primary-text-color)); margin: 0 0 8px; }
  .dial { flex: 1 1 auto; min-height: 0; display: flex; justify-content: center; align-items: center; outline: none; border-radius: 50%; }
  .dial:focus-visible { box-shadow: 0 0 0 2px var(--primary-color); }
  svg { display: block; width: 100%; height: 100%; max-height: 100%; aspect-ratio: 1; overflow: visible; touch-action: pan-y pinch-zoom; user-select: none; -webkit-user-select: none; font-family: inherit; cursor: pointer; }
  .message { padding: 8px 0; color: var(--secondary-text-color); }
  .hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
  text { font-variant-numeric: tabular-nums; }
`;

class StroemuretDialCard extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._stateObj = undefined;
    this._selection = null;
    this._hover = null;
    this._dragging = false;
    this._started = null;
    this._frame = null;
    this._timer = null;
    this._idle = null;
    this.attachShadow({ mode: "open" });
  }

  // --- Lovelace ---

  setConfig(config) {
    if (!config || (config.entity !== undefined && typeof config.entity !== "string")) {
      throw new Error("entity skal være en sensor, fx sensor.stromuret_radius_elpris");
    }
    this._config = { ...config };
    this._build();
    this._render();
  }

  set hass(hass) {
    const previous = this._hass;
    this._hass = hass;
    const entity = this._entityId();
    const stateObj = entity ? hass.states[entity] : undefined;
    const changed =
      !previous ||
      stateObj !== this._stateObj ||
      previous.themes?.darkMode !== hass.themes?.darkMode ||
      previous.locale?.language !== hass.locale?.language;
    this._stateObj = stateObj;
    if (changed) this._render();
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    return 7;
  }

  getGridOptions() {
    return { columns: 12, rows: 7, min_columns: 4, min_rows: 4 };
  }

  static getStubConfig(hass) {
    const entity = StroemuretDialCard.findEntity(hass);
    return entity ? { entity } : {};
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", selector: { entity: { domain: "sensor" } } },
        { name: "title", selector: { text: {} } },
      ],
    };
  }

  /** Strømuret-integrationens elpris-sensor, ellers den første med `raw_today`. */
  static findEntity(hass) {
    const sensors = Object.keys(hass?.states ?? {}).filter((id) => id.startsWith("sensor."));
    return (
      sensors.find((id) => {
        const a = hass.states[id].attributes;
        return Array.isArray(a.prices) && "includes_fees" in a;
      }) ?? sensors.find((id) => Array.isArray(hass.states[id].attributes.raw_today))
    );
  }

  connectedCallback() {
    this._timer = setInterval(() => this._render(), 20 * 1000);
    this._render();
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    clearTimeout(this._idle);
    if (this._frame) cancelAnimationFrame(this._frame);
    this._frame = null;
    this._started = null;
  }

  // --- Opbygning ---

  _entityId() {
    return this._config?.entity || (this._hass ? StroemuretDialCard.findEntity(this._hass) : undefined);
  }

  _texts() {
    const language = this._hass?.locale?.language ?? this._hass?.language ?? "da";
    return language.startsWith("da") ? TEXTS.da : TEXTS.en;
  }

  _build() {
    if (this._dial) return;
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <ha-card>
        <div class="title" hidden></div>
        <div class="dial" tabindex="0" role="group">
          <svg viewBox="0 0 ${SIZE} ${SIZE}" role="img"></svg>
        </div>
        <div class="message" hidden></div>
        <div class="hidden" aria-live="polite"></div>
      </ha-card>`;
    this._title = this.shadowRoot.querySelector(".title");
    this._dial = this.shadowRoot.querySelector(".dial");
    this._svg = this.shadowRoot.querySelector("svg");
    this._message = this.shadowRoot.querySelector(".message");
    this._live = this.shadowRoot.querySelector("[aria-live]");

    this._svg.addEventListener("pointerdown", (event) => this._pointerDown(event));
    this._svg.addEventListener("pointermove", (event) => this._pointerMove(event));
    for (const type of ["pointerup", "pointercancel"]) this._svg.addEventListener(type, () => (this._dragging = false));
    this._svg.addEventListener("pointerleave", () => {
      if (this._hover !== null) {
        this._hover = null;
        this._render();
      }
    });
    this._dial.addEventListener("keydown", (event) => this._key(event));
  }

  _showMessage(text) {
    this._dial.hidden = true;
    this._message.hidden = false;
    this._message.textContent = text;
  }

  // --- Tegning ---

  _render() {
    if (!this._config || !this._hass || !this._dial) return;
    const t = this._texts();
    const title = this._config.title;
    this._title.hidden = !title;
    this._title.textContent = title ?? "";

    const entity = this._entityId();
    if (!entity) return this._showMessage(t.noEntity);
    const stateObj = this._hass.states[entity];
    if (!stateObj) return this._showMessage(t.missing.replace("%s", entity));
    const hours = readHours(stateObj);
    if (!hours || hours.length === 0) return this._showMessage(t.noPrices);

    const now = Date.now();
    const slots = dialSlots(hours, now);
    if (slots.length === 0) return this._showMessage(t.noPrices);
    this._slots = slots;
    this._dial.hidden = false;
    this._message.hidden = true;

    // Søjlerne folder sig ud, og viseren svinger på plads, første gang uret vises.
    if (this._started === null) {
      const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      this._started = reduce ? -Infinity : performance.now();
      if (!reduce) this._animate();
    }
    const elapsed = (performance.now() - this._started) / 1000;
    const appear = Math.min(1, elapsed / 1.5);
    const swing = elapsed > 3 ? 1 : spring(elapsed);

    const dark = Boolean(this._hass.themes?.darkMode);
    const colorOf = (level) => LEVEL_COLOR[level][dark ? "dark" : "light"];
    const nowParts = danish(now);
    const nowHours = nowParts.hour + nowParts.minute / 60;

    const top = Math.max(...slots.map((slot) => slot.price), 0.01);
    const length = (slot) => Math.max(6, ((OUTER - INNER) * Math.max(slot.price, 0)) / top);
    const selected = this._hover ?? this._selection;
    const shown =
      slots.find((slot) => slot.start === selected) ??
      slots.find((slot) => now >= slot.start && now < slot.end) ??
      slots.find((slot) => !slot.isPast);

    const parts = [];
    parts.push(
      `<defs><filter id="shadow" x="-30%" y="-30%" width="160%" height="160%">` +
        `<feDropShadow dx="0" dy="5" stdDeviation="7" flood-color="#000" flood-opacity="${dark ? 0.35 : 0.11}"/></filter></defs>`,
    );

    // Skiven med et blødt skær under og en tynd kant.
    parts.push(
      `<circle cx="${C}" cy="${C}" r="${r2(FACE)}" style="fill: var(--ha-card-background, var(--card-background-color, #fff))" filter="url(#shadow)"/>`,
      `<circle cx="${C}" cy="${C}" r="${r2(FACE)}" fill="none" style="stroke: var(--divider-color, #E4E2DD)" stroke-width="1"/>`,
    );

    // Tallene står i stedet for mærket ved hver sjette time.
    for (let hour = 0; hour < 24; hour++) {
      if (hour % 6 === 0) continue;
      const major = hour % 3 === 0;
      const [x1, y1] = point(hour, FACE - 5);
      const [x2, y2] = point(hour, FACE - (major ? 14 : 10));
      parts.push(
        `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" style="stroke: var(--primary-text-color)" stroke-opacity="${major ? 0.6 : 0.25}" stroke-width="${major ? 2 : 1.5}" stroke-linecap="round"/>`,
      );
    }
    for (const hour of [0, 6, 12, 18]) {
      const [x, y] = point(hour, FACE - NUMERAL_INSET);
      parts.push(
        `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="central" font-size="${r2(SIZE * 0.038)}" font-weight="700" style="fill: var(--primary-text-color)">${pad(hour)}</text>`,
      );
    }

    // Søjlerne.
    const nowHour = Math.floor(nowHours);
    for (const slot of slots) {
      const isCurrent = now >= slot.start && now < slot.end;
      const isSelected = selected === slot.start;
      const turn = (slot.hour - nowHour + 24) % 24;
      const progress = easeOutBack(Math.min(1, Math.max(0, (appear * 1500 - turn * 18) / 600)));
      const barLength = Math.max(4, length(slot) * progress);
      const color = colorOf(slot.level);
      const rotate = `transform="rotate(${r2((slot.hour + 0.5) * 15)} ${C} ${C})"`;
      if (isCurrent) {
        parts.push(`<path d="${barPath(barLength + 2, 6)}" fill="${color}" fill-opacity="0.3" ${rotate}/>`);
      }
      parts.push(`<path d="${barPath(barLength)}" fill="${color}" fill-opacity="${slot.isPast && !isSelected ? 0.28 : 1}" ${rotate}/>`);
      if (isSelected) {
        parts.push(`<path d="${barPath(barLength)}" fill="none" style="stroke: var(--primary-text-color)" stroke-width="2" ${rotate}/>`);
      }
    }

    // Ved midnat skifter uret dag: ugedagene står på hver sin side af stregen.
    const tomorrow = slots.find((slot) => !slot.isPast && slot.day !== nowParts.day);
    if (tomorrow) {
      const tips = Math.max(0, ...slots.filter((slot) => slot.hour === 23 || slot.hour === 0).map(length));
      const radius = INNER + tips + 13;
      const [lx1, ly1] = point(0, INNER + 2);
      const [lx2, ly2] = point(0, radius + 7);
      const weekday = (ms) =>
        new Intl.DateTimeFormat(t.locale, { weekday: "short", timeZone: ZONE }).format(ms).replace(".", "").toLocaleUpperCase(t.locale);
      const style = `font-size="${r2(SIZE * 0.03)}" font-weight="700" dominant-baseline="central" style="fill: var(--secondary-text-color)"`;
      parts.push(
        `<line x1="${lx1}" y1="${ly1}" x2="${lx2}" y2="${ly2}" style="stroke: var(--secondary-text-color)" stroke-opacity="0.45" stroke-width="1"/>`,
        `<text x="${C - 8}" y="${r2(C - radius)}" text-anchor="end" ${style}>${escapeHtml(weekday(now))}</text>`,
        `<text x="${C + 8}" y="${r2(C - radius)}" text-anchor="start" ${style}>${escapeHtml(weekday(tomorrow.start))}</text>`,
      );
    }

    // Prisen står på skiven i den halvdel, viseren ikke peger ind i (kl. 12 står nederst).
    let spoken = "";
    if (shown) {
      const side = nowHours >= 6 && nowHours < 18 ? -1 : 1;
      const caption = this._caption(shown, now, nowParts.day, t);
      const priceText = new Intl.NumberFormat(t.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(shown.price);
      const unit = this._unitText(stateObj, t);
      const pillY = C + side * FACE * 0.52;
      const pillHeight = Math.max(PILL.badge, PILL.price * 1.15) + 2 * PILL.padY;
      const fg = LEVEL_FOREGROUND[shown.level];
      parts.push(
        `<text x="${C}" y="${r2(C + side * FACE * 0.24)}" text-anchor="middle" dominant-baseline="central" font-size="${r2(SIZE * 0.034)}" font-weight="600" style="fill: var(--secondary-text-color)">${escapeHtml(caption)}</text>`,
        `<g class="pill">`,
        `<rect class="pill-back" y="${r2(pillY - pillHeight / 2)}" height="${r2(pillHeight)}" rx="${r2(pillHeight / 2)}" fill="${colorOf(shown.level)}"/>`,
        `<g class="pill-badge">${badge(shown.level, 0, pillY, PILL.badge, fg)}</g>`,
        `<text class="pill-price" y="${r2(pillY)}" dominant-baseline="central" font-size="${r2(PILL.price)}" font-weight="700" fill="${fg}">${escapeHtml(priceText)}</text>`,
        unit
          ? `<text class="pill-unit" y="${r2(pillY + PILL.price * 0.16)}" dominant-baseline="central" font-size="${r2(PILL.unit)}" font-weight="600" fill="${fg}" fill-opacity="0.85">${escapeHtml(unit)}</text>`
          : "",
        `</g>`,
      );
      spoken = t.spoken.replace("%1", caption).replace("%2", priceText).replace("%3", t.level[shown.level]);
    }

    // Timeviseren går én gang rundt i døgnet og peger på nu.
    const handAngle = r2((nowHours + (swing - 1) * 3) * 15);
    const tipY = C - HAND;
    const tailY = C + 9;
    const blade = `M${r2(C - 3.25)} ${tailY}L${r2(C - 1.25)} ${r2(tipY)}L${r2(C + 1.25)} ${r2(tipY)}L${r2(C + 3.25)} ${tailY}Z`;
    parts.push(
      `<g transform="rotate(${handAngle} ${C} ${C})">`,
      `<path d="${blade}" fill="none" stroke="#000" stroke-opacity="0.18" stroke-width="1.5"/>`,
      `<path d="${blade}" style="fill: var(--primary-text-color)"/>`,
      `<circle cx="${C}" cy="${r2(tipY)}" r="1.25" style="fill: var(--primary-text-color)"/>`,
      `<circle cx="${C}" cy="${tailY}" r="3.25" style="fill: var(--primary-text-color)"/>`,
      `</g>`,
      `<circle cx="${C}" cy="${C}" r="6.5" style="fill: var(--primary-text-color)"/>`,
      `<circle cx="${C}" cy="${C}" r="2" style="fill: var(--ha-card-background, var(--card-background-color, #fff))"/>`,
    );

    this._svg.innerHTML = parts.join("");
    this._layoutPill();

    this._dial.setAttribute("aria-label", `${t.dial}. ${t.keys}`);
    this._svg.setAttribute("aria-label", spoken ? `${t.dial}. ${spoken}` : t.dial);
    if (this._live.textContent !== spoken) this._live.textContent = spoken;
  }

  /** Mærket med prisen centreres, når teksten er målt. Er kortet skjult, skønnes bredden. */
  _layoutPill() {
    const price = this._svg.querySelector(".pill-price");
    if (!price) return;
    const unit = this._svg.querySelector(".pill-unit");
    const measure = (element, size) => {
      let width = 0;
      try {
        width = element.getComputedTextLength();
      } catch (error) {
        width = 0;
      }
      return width > 0 ? width : element.textContent.length * size * 0.56;
    };
    const priceWidth = measure(price, PILL.price);
    const unitWidth = unit ? measure(unit, PILL.unit) : 0;
    const unitGap = unit ? PILL.unit * 0.35 : 0;
    const content = PILL.badge + PILL.gap + priceWidth + unitGap + unitWidth;
    const left = C - content / 2;
    this._svg.querySelector(".pill-badge").setAttribute("transform", `translate(${r2(left + PILL.badge / 2)} 0)`);
    price.setAttribute("x", r2(left + PILL.badge + PILL.gap));
    if (unit) unit.setAttribute("x", r2(left + PILL.badge + PILL.gap + priceWidth + unitGap));
    const back = this._svg.querySelector(".pill-back");
    back.setAttribute("x", r2(left - PILL.padX));
    back.setAttribute("width", r2(content + 2 * PILL.padX));
  }

  _caption(slot, now, today, t) {
    if (now >= slot.start && now < slot.end) return t.now;
    const range = `${pad(slot.hour)}–${pad((slot.hour + 1) % 24 || 24)}`;
    if (slot.isPast) return t.earlier.replace("%s", range);
    return (slot.day === today ? t.today : t.tomorrow).replace("%s", range);
  }

  _unitText(stateObj, t) {
    const unit = stateObj.attributes.unit_of_measurement;
    if (!unit) return "";
    return unit === "DKK/kWh" || unit === "kr/kWh" ? t.kr : unit;
  }

  _animate() {
    const step = () => {
      this._frame = null;
      this._render();
      if (this.isConnected && performance.now() - this._started < 3000) this._frame = requestAnimationFrame(step);
    };
    this._frame = requestAnimationFrame(step);
  }

  // --- Betjening ---

  /** En valgt time står i et minut og går så tilbage til nu, så et vægpanel ikke bliver hængende. */
  _select(start) {
    this._selection = start;
    clearTimeout(this._idle);
    if (start !== null) {
      this._idle = setTimeout(() => {
        this._selection = null;
        this._render();
      }, 60 * 1000);
    }
    this._render();
  }

  _locate(event) {
    const matrix = this._svg.getScreenCTM();
    if (!matrix) return null;
    const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    const dx = p.x - C;
    const dy = p.y - C;
    let degrees = (Math.atan2(dy, dx) * 180) / Math.PI + 90;
    if (degrees < 0) degrees += 360;
    const clockHour = Math.min(23, Math.floor(degrees / 15));
    return { distance: Math.hypot(dx, dy), slot: this._slots?.find((slot) => slot.hour === clockHour) ?? null };
  }

  _pointerDown(event) {
    const hit = this._locate(event);
    if (!hit) return;
    if (hit.distance < TOUCH || !hit.slot) {
      this._hover = null;
      this._select(null);
      return;
    }
    if (hit.distance > OUTER + 8) return;
    this._dragging = true;
    this._svg.setPointerCapture?.(event.pointerId);
    // Et tryk på den valgte time går tilbage til nu.
    this._select(this._selection === hit.slot.start && event.pointerType !== "mouse" ? null : hit.slot.start);
  }

  _pointerMove(event) {
    const hit = this._locate(event);
    if (!hit) return;
    const inRing = hit.distance >= TOUCH && hit.distance <= OUTER + 8 && hit.slot;
    if (this._dragging) {
      if (inRing && hit.slot.start !== this._selection) this._select(hit.slot.start);
      return;
    }
    if (event.pointerType === "mouse") {
      const hover = inRing ? hit.slot.start : null;
      if (hover !== this._hover) {
        this._hover = hover;
        this._render();
      }
    }
  }

  _key(event) {
    const upcoming = (this._slots ?? []).filter((slot) => !slot.isPast);
    if (upcoming.length === 0) return;
    const now = Date.now();
    const current = this._selection ?? upcoming.find((slot) => now >= slot.start && now < slot.end)?.start ?? upcoming[0].start;
    const index = Math.max(0, upcoming.findIndex((slot) => slot.start === current));
    let next;
    if (event.key === "ArrowRight" || event.key === "ArrowUp") next = upcoming[Math.min(upcoming.length - 1, index + 1)].start;
    else if (event.key === "ArrowLeft" || event.key === "ArrowDown") next = upcoming[Math.max(0, index - 1)].start;
    else if (event.key === "Escape" || event.key === "Home") next = null;
    else return;
    event.preventDefault();
    this._select(next);
  }
}

if (!customElements.get("stroemuret-dial-card")) {
  customElements.define("stroemuret-dial-card", StroemuretDialCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "stroemuret-dial-card",
    name: "Strømuret",
    description: "Elprisen det næste døgn som et 24-timers ur, som i Strømuret-appen.",
    preview: true,
    documentationURL: "https://github.com/Joachimdj/homeassistant-stromuret",
  });
  console.info(`%c STRØMURET %c ${CARD_VERSION} `, "background:#00A08A;color:#fff;font-weight:700", "background:#14110C;color:#fff");
}
