import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path


SOURCE = Path("/run/readsb/aircraft.json")
DATABASE = Path(__file__).with_name("skyscope.db")
INTERVAL_SECONDS = 10


CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY,
    captured_at INTEGER NOT NULL,
    icao TEXT NOT NULL,
    callsign TEXT,
    latitude REAL,
    longitude REAL,
    altitude TEXT,
    ground_speed REAL,
    track REAL,
    signal REAL,
    messages INTEGER NOT NULL,
    UNIQUE(captured_at, icao)
)
"""


INSERT_OBSERVATION = """
INSERT OR IGNORE INTO observations (
    captured_at,
    icao,
    callsign,
    latitude,
    longitude,
    altitude,
    ground_speed,
    track,
    signal,
    messages
)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def collect_once():
    with SOURCE.open(encoding="utf-8") as file:
        snapshot = json.load(file)

    captured_at = int(snapshot["now"])
    rows = []

    for aircraft in snapshot.get("aircraft", []):
        if not aircraft.get("hex"):
            continue

        if aircraft.get("messages", 0) < 2:
            continue

        if aircraft.get("seen", 999) > 10:
            continue

        rows.append(
            (
                captured_at,
                aircraft["hex"],
                (aircraft.get("flight") or "").strip() or None,
                aircraft.get("lat"),
                aircraft.get("lon"),
                aircraft.get("alt_baro"),
                aircraft.get("gs"),
                aircraft.get("track"),
                aircraft.get("rssi"),
                aircraft.get("messages", 0),
            )
        )

    with sqlite3.connect(DATABASE) as connection:
        connection.execute(CREATE_TABLE)
        connection.executemany(INSERT_OBSERVATION, rows)
        saved = connection.total_changes

    return saved


def main():
    print(f"SkyScope-tallennin käynnissä. Väli: {INTERVAL_SECONDS} s")
    print(f"Tietokanta: {DATABASE}")

    try:
        while True:
            try:
                saved = collect_once()

                if saved > 0:
                    current_time = datetime.now().astimezone()
                    timestamp = current_time.isoformat(timespec="seconds")
                    print(f"{timestamp}: tallennettu {saved} havaintoa")

            except (OSError, json.JSONDecodeError, sqlite3.Error) as error:
                print(f"Tallennusvirhe: {error}")

            time.sleep(INTERVAL_SECONDS)

    except KeyboardInterrupt:
        print("\nSkyScope-tallennin pysäytetty.")


if __name__ == "__main__":
    main()
