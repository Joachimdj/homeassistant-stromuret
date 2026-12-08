#!/usr/bin/env python3
"""Gør den lokale test-instans klar uden at klikke: testbruger, velkomst og Strømuret sat op for et netselskab.

Brugernavn og en tilfældig adgangskode gemmes i dev/ha-config/.test-login (ligger i .gitignore).
Kør:  python3 dev/onboard.py [GLN]   (standard: Radius)
"""

from __future__ import annotations

import json
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8124"
CLIENT = f"{BASE}/"
LOGIN = Path(__file__).resolve().parent / "ha-config" / ".test-login"


def call(method: str, path: str, body: dict | None = None, token: str | None = None, form: bool = False):
    data = None
    headers = {}
    if body is not None:
        data = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=30) as response:
        text = response.read().decode()
        return json.loads(text) if text else None


def wait_for_server() -> None:
    """Venter, til Home Assistant svarer. Login-siden kræver ikke adgang og spammer ikke loggen."""
    for _ in range(120):
        try:
            call("GET", "/auth/providers")
            return
        except urllib.error.HTTPError:
            return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(2)
    sys.exit("Home Assistant svarer ikke på " + BASE)


def onboarding_steps() -> dict[str, bool]:
    """Velkomstens trin. Er den overstået, findes adressen ikke længere."""
    try:
        return {step["step"]: step["done"] for step in call("GET", "/api/onboarding")}
    except urllib.error.HTTPError:
        return {"user": True}


def access_token() -> str:
    steps = onboarding_steps()
    if not steps.get("user"):
        password = secrets.token_urlsafe(18)
        answer = call("POST", "/api/onboarding/users", {"client_id": CLIENT, "name": "Test", "username": "test", "password": password, "language": "da"})
        tokens = call("POST", "/auth/token", {"grant_type": "authorization_code", "code": answer["auth_code"], "client_id": CLIENT}, form=True)
        LOGIN.write_text(json.dumps({"username": "test", "password": password, "refresh_token": tokens["refresh_token"]}))
        token = tokens["access_token"]
        for step, body in [("core_config", {}), ("analytics", {}), ("integration", {"client_id": CLIENT, "redirect_uri": CLIENT})]:
            if not steps.get(step):
                call("POST", f"/api/onboarding/{step}", body, token)
        return token
    saved = json.loads(LOGIN.read_text())
    return call("POST", "/auth/token", {"grant_type": "refresh_token", "refresh_token": saved["refresh_token"], "client_id": CLIENT}, form=True)["access_token"]


def main() -> None:
    company = sys.argv[1] if len(sys.argv) > 1 else "5790000705689"
    wait_for_server()
    token = access_token()

    entries = call("GET", "/api/config/config_entries/entry?domain=stroemuret", token=token)
    if not entries:
        flow = call("POST", "/api/config/config_entries/flow", {"handler": "stroemuret", "show_advanced_options": False}, token)
        options = flow["data_schema"][0]["selector"]["select"]["options"]
        print(f"Opsætningen viser {len(options)} valg, fx {options[0]['label']!r} og {options[-1]['label']!r}")
        result = call("POST", f"/api/config/config_entries/flow/{flow['flow_id']}", {"company": company}, token)
        print("Opsætning:", result["type"], result.get("title"))
        time.sleep(3)

    for state in call("GET", "/api/states", token=token):
        if state["entity_id"].startswith("sensor.stromuret"):
            attributes = {key: value for key, value in state["attributes"].items() if key != "prices"}
            print(state["entity_id"], "=", state["state"], json.dumps(attributes, ensure_ascii=False))
            if "prices" in state["attributes"]:
                print("   prices:", len(state["attributes"]["prices"]), "timer")


if __name__ == "__main__":
    main()
