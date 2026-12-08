#!/usr/bin/env python3
"""Tager skærmbillederne til README'en fra den lokale test-instans (se README → Udvikling).

Styrer Google Chrome uden vindue over DevTools-protokollen, så billederne bliver skarpe (2×) og kun viser
kortet eller dialogen. Kræver Chrome og Python-pakken websockets. Billederne gemmes i docs/.

Kør:  python3 dev/screenshots.py [navn ...]   (uden navne tages alle)
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"
BASE = "http://127.0.0.1:8124"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
PORT = 9333

# Finder et element gennem alle shadow roots, som Home Assistants brugerflade er bygget af.
FIND = """
window.__find = (pred, root = document) => {
  for (const el of root.querySelectorAll('*')) {
    if (pred(el)) return el;
    if (el.shadowRoot) { const hit = window.__find(pred, el.shadowRoot); if (hit) return hit; }
  }
  return null;
};
"""

CARD = "el => el.tagName === 'STROEMURET-DIAL-CARD'"
DIALOG = "el => el.tagName === 'DIALOG' && el.open"

COG = "el => el.tagName === 'HA-ICON-BUTTON' && (el.path || '').startsWith('M12,8A4,4')"
OK = "el => el.tagName === 'HA-BUTTON' && el.textContent.trim() === 'OK'"

# Hvert trin er (vent på dette element, kør så dette JavaScript).
SHOTS = {
    "kort-lys": dict(path="/stroemuret-test/sections", theme="light", width=520, target=CARD),
    "kort-moerk": dict(
        path="/stroemuret-test/sections",
        theme="dark",
        width=520,
        target=CARD,
        # Vaskemaskinens timer fremhæves på uret.
        steps=[(CARD, f"window.__find({CARD}).shadowRoot.querySelector('[data-appliance=washer]').click()")],
    ),
    "kun-uret": dict(path="/stroemuret-test/compact", theme="light", width=520, target=CARD),
    "sensorer": dict(path="/stroemuret-test/sections", theme="light", width=520, target="el => el.tagName === 'HUI-ENTITIES-CARD'"),
    "apparater": dict(
        path="/config/integrations/integration/stroemuret",
        theme="light",
        width=700,
        height=1700,
        target=DIALOG,
        margin=0,
        steps=[
            # Tandhjulet ved opsætningen åbner indstillingerne.
            (COG, f"window.__find({COG}).click()"),
            # Tørretumbler og elbil foldes sammen, så billedet ikke bliver for højt.
            (DIALOG, "(() => { const panels = []; const walk = (root) => { for (const el of root.querySelectorAll('*')) {"
                     " if (el.tagName === 'HA-EXPANSION-PANEL') panels.push(el); if (el.shadowRoot) walk(el.shadowRoot); } };"
                     " walk(document); panels.slice(2).forEach((panel) => { panel.expanded = false; }); return panels.length; })()"),
        ],
    ),
    "opsaetning": dict(
        path="/config/integrations/dashboard/add?domain=stroemuret",
        theme="light",
        width=700,
        target=DIALOG,
        margin=0,
        # Home Assistant spørger først, om integrationen skal sættes op.
        steps=[(OK, f"window.__find({OK}).click()")],
    ),
}


class Page:
    def __init__(self, socket) -> None:
        self.socket = socket
        self.counter = 0

    async def send(self, method: str, **params):
        self.counter += 1
        number = self.counter
        await self.socket.send(json.dumps({"id": number, "method": method, "params": params}))
        while True:
            message = json.loads(await self.socket.recv())
            if message.get("id") == number:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return message.get("result", {})

    async def evaluate(self, expression: str):
        result = await self.send("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            raise RuntimeError(result["exceptionDetails"].get("exception", {}).get("description", expression))
        return result["result"].get("value")

    async def wait_for(self, predicate: str, timeout: float = 45) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if await self.evaluate(f"!!(window.__find && window.__find({predicate}))"):
                return
            await asyncio.sleep(0.5)
        raise TimeoutError(f"Fandt ikke {predicate}")


async def take(page: Page, name: str, shot: dict) -> None:
    width, height = shot["width"], shot.get("height", 1600)
    await page.send("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=2, mobile=False)
    await page.send("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": shot["theme"]}])
    await page.send("Page.navigate", url=BASE + shot["path"])
    await asyncio.sleep(1)
    for wait, script in shot.get("steps", []):
        await page.wait_for(wait)
        await asyncio.sleep(2.5)
        await page.evaluate(script)
        await asyncio.sleep(1.5)
    await page.wait_for(shot["target"])
    # Uret folder sig ud og viseren svinger på plads i omkring tre sekunder.
    await asyncio.sleep(4)
    x, y, w, h = await page.evaluate(
        f"(() => {{ const r = window.__find({shot['target']}).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }})()"
    )
    margin = shot.get("margin", 12)
    clip = dict(x=max(0, x - margin), y=max(0, y - margin), width=w + 2 * margin, height=h + 2 * margin, scale=1)
    result = await page.send("Page.captureScreenshot", format="png", clip=clip, captureBeyondViewport=True)
    path = OUT / f"{name}.png"
    path.write_bytes(base64.b64decode(result["data"]))
    print(f"{path.relative_to(ROOT)}  {round(w)}×{round(h)}")


async def main(names: list[str]) -> None:
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        chrome = subprocess.Popen(
            [CHROME, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}", "--lang=da",
             "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(50):
                try:
                    targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list"))
                    break
                except OSError:
                    await asyncio.sleep(0.2)
            target = next(t for t in targets if t["type"] == "page")
            async with websockets.connect(target["webSocketDebuggerUrl"], max_size=None) as socket:
                page = Page(socket)
                await page.send("Page.enable")
                await page.send("Page.addScriptToEvaluateOnNewDocument", source=FIND)
                # Brugerfladen på dansk: Home Assistant ser først efter et valgt sprog i browseren.
                await page.send("Page.navigate", url=BASE + "/")
                await asyncio.sleep(3)
                await page.evaluate("localStorage.setItem('selectedLanguage', JSON.stringify('da'))")
                for name in names or SHOTS:
                    await take(page, name, SHOTS[name])
        finally:
            chrome.terminate()
            chrome.wait(timeout=10)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
