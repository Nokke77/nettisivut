"""SkyScope-valvonta: lähettää Healthchecks.io-pingit.

Ajetaan systemd-ajastimella 5 minuutin välein.

1. Sydämenlyönti: pingataan aina. Jos pingi jää tulematta, Pi on
   sammunut tai verkko on poikki.
2. Vastaanotto: pingataan vain, jos readsb:n viestilaskuri on kasvanut
   edellisestä ajosta ja keräin on kirjoittanut kantaan äskettäin.
   Muuten lähetetään pelkkä lokimerkintä (/log), joka ei muuta tilaa.
   Healthchecks hälyttää, kun onnistunutta pingiä ei ole tullut
   jaksoon + armonaikaan.

Osoitteet luetaan ympäristömuuttujista (root-only env-tiedosto Pi:llä).
Tähän tiedostoon ei kirjoiteta salaisuuksia eikä sijaintia.
"""

import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


DEFAULTS = {
    "SKYSCOPE_AIRCRAFT_PATH": "/run/readsb/aircraft.json",
    "SKYSCOPE_DATABASE_PATH": "/home/noel/skyscope/skyscope.db",
    "SKYSCOPE_HEALTH_STATE_PATH": "/var/lib/skyscope-health/state.json",
    "SKYSCOPE_MAX_DB_AGE_SECONDS": "1800",
    "SKYSCOPE_MAX_AIRCRAFT_JSON_AGE_SECONDS": "120",
}


def setting(environ, name):
    return environ.get(name) or DEFAULTS[name]


def read_readsb(path):
    """Palauttaa (snapshotin aika, viestilaskuri)."""
    with Path(path).open(encoding="utf-8") as file:
        snapshot = json.load(file)
    return float(snapshot["now"]), int(snapshot["messages"])


def newest_observation(path):
    """Palauttaa uusimman havainnon ajan (epoch s) tai None."""
    uri = f"file:{Path(path)}?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=5) as connection:
        row = connection.execute(
            "SELECT MAX(captured_at) FROM observations"
        ).fetchone()
    return row[0] if row and row[0] is not None else None


def load_state(path):
    try:
        with Path(path).open(encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    path = Path(path)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state), encoding="utf-8")
    temporary.replace(path)


def check_reception(environ, now, state):
    """Palauttaa (ok, syy, uusi tila)."""
    new_state = dict(state)
    problems = []

    try:
        snapshot_time, messages = read_readsb(
            setting(environ, "SKYSCOPE_AIRCRAFT_PATH")
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        problems.append(f"aircraft.json ei luettavissa: {error}")
    else:
        previous = state.get("messages")
        new_state["messages"] = messages
        max_age = float(setting(environ, "SKYSCOPE_MAX_AIRCRAFT_JSON_AGE_SECONDS"))

        if now - snapshot_time > max_age:
            problems.append(
                f"aircraft.json vanha ({int(now - snapshot_time)} s)"
            )
        elif previous is None:
            problems.append("ensimmäinen ajo, ei vertailukohtaa")
        elif messages < previous:
            # readsb käynnistyi uudelleen ja laskuri nollautui.
            if messages == 0:
                problems.append("readsb käynnistyi uudelleen, 0 viestiä")
        elif messages == previous:
            problems.append(f"viestimäärä ei kasva ({messages})")

    try:
        newest = newest_observation(setting(environ, "SKYSCOPE_DATABASE_PATH"))
    except sqlite3.Error as error:
        problems.append(f"kanta ei luettavissa: {error}")
    else:
        max_age = float(setting(environ, "SKYSCOPE_MAX_DB_AGE_SECONDS"))
        if newest is None:
            problems.append("kannassa ei havaintoja")
        elif now - newest > max_age:
            problems.append(f"uusin havainto {int((now - newest) / 60)} min vanha")

    if problems:
        return False, "; ".join(problems), new_state
    return True, "vastaanotto ok", new_state


def ping(url, body="", timeout=10, attempts=3, opener=urllib.request.urlopen):
    data = body.encode("utf-8")
    for attempt in range(attempts):
        try:
            with opener(url, data=data, timeout=timeout):
                return True
        except (urllib.error.URLError, OSError):
            if attempt + 1 < attempts:
                time.sleep(2 ** attempt)
    return False


def run(environ, now=None, pinger=ping):
    now = time.time() if now is None else now
    heartbeat_url = environ.get("SKYSCOPE_HC_HEARTBEAT_URL")
    reception_url = environ.get("SKYSCOPE_HC_RECEPTION_URL")
    if not heartbeat_url or not reception_url:
        print("Puuttuu SKYSCOPE_HC_HEARTBEAT_URL tai SKYSCOPE_HC_RECEPTION_URL")
        return 2

    sent = [pinger(heartbeat_url, "pi elossa")]

    state_path = setting(environ, "SKYSCOPE_HEALTH_STATE_PATH")
    ok, reason, new_state = check_reception(environ, now, load_state(state_path))
    try:
        save_state(state_path, new_state)
    except OSError as error:
        print(f"Tilan tallennus epäonnistui: {error}")

    target = reception_url if ok else reception_url.rstrip("/") + "/log"
    sent.append(pinger(target, reason))
    print(("OK: " if ok else "VIKA: ") + reason)

    if not all(sent):
        print("Healthchecks-pingin lähetys epäonnistui")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run(os.environ))
