import sys
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from exporter import (
    add_current_altitudes,
    build_current_aircraft,
    collect_health,
    cpu_temperature_c,
    group_passes,
    memory_megabytes,
    newest_observation_at,
    parse_throttled,
    read_observations,
)


class ExporterTests(unittest.TestCase):
    def test_gap_over_fifteen_minutes_starts_a_new_pass(self):
        rows = [
            {"captured_at": "2026-08-30T10:00:00Z", "icao": "abc123", "callsign": "FIN1", "latitude": 1.0, "longitude": 0.0},
            {"captured_at": "2026-08-30T10:15:00Z", "icao": "abc123", "callsign": "FIN1", "latitude": 0.8, "longitude": 0.0},
            {"captured_at": "2026-08-30T10:30:01Z", "icao": "abc123", "callsign": "FIN1", "latitude": 0.6, "longitude": 0.0},
        ]
        passes = group_passes(rows)
        self.assertEqual(len(passes), 2)
        self.assertEqual(passes[1]["first_seen"], "2026-08-30T10:00:00Z")
        self.assertEqual(passes[1]["last_seen"], "2026-08-30T10:15:00Z")

    def test_pass_identifier_stays_stable_when_pass_grows(self):
        first = {"captured_at": "2026-08-30T10:00:00Z", "icao": "abc123", "callsign": None, "latitude": None, "longitude": None}
        second = {"captured_at": "2026-08-30T10:05:00Z", "icao": "abc123", "callsign": "FIN1", "latitude": 1.0, "longitude": 0.0}
        initial_id = group_passes([first])[0]["id"]
        grown_id = group_passes([first, second])[0]["id"]
        self.assertEqual(initial_id, grown_id)

    def test_pass_altitude_range_is_collected_without_guessing_missing_values(self):
        rows = [
            {"captured_at": "2026-08-30T10:00:00Z", "icao": "abc123", "callsign": "FIN1", "latitude": 1.0, "longitude": 0.0, "altitude_ft": 12000},
            {"captured_at": "2026-08-30T10:05:00Z", "icao": "abc123", "callsign": "FIN1", "latitude": 0.8, "longitude": 0.0, "altitude_ft": 9000},
        ]

        flight_pass = group_passes(rows)[0]

        self.assertEqual(flight_pass["min_altitude_ft"], 9000)
        self.assertEqual(flight_pass["max_altitude_ft"], 12000)

    def test_current_readsb_altitude_completes_the_active_pass(self):
        flight_pass = group_passes([
            {"captured_at": "2026-08-30T10:00:00Z", "icao": "abc123", "callsign": "FIN1", "latitude": None, "longitude": None}
        ])[0]

        add_current_altitudes([flight_pass], [{
            "icao": "ABC123",
            "altitude_ft": 10000,
            "seen_at": "2026-08-30T10:00:20Z",
        }])

        self.assertEqual(flight_pass["min_altitude_ft"], 10000)
        self.assertEqual(flight_pass["max_altitude_ft"], 10000)

    def test_missing_position_is_kept_without_distance(self):
        payload = {
            "now": 1788084000,
            "aircraft": [{
                "hex": "abc123",
                "flight": " FIN1 ",
                "alt_baro": "ground",
                "seen": 1.5,
                "r": " oh-ati ",
                "t": "at75",
                "desc": " ATR 72-500 ",
                "ownOp": " Finnair   Oyj ",
                "dbFlags": 0,
            }],
        }
        _, aircraft = build_current_aircraft(
            payload, datetime(2026, 8, 30, 10, tzinfo=timezone.utc)
        )
        self.assertEqual(len(aircraft), 1)
        self.assertIsNone(aircraft[0]["latitude"])
        self.assertIsNone(aircraft[0]["longitude"])
        self.assertNotIn("distance_km", aircraft[0])
        self.assertEqual(aircraft[0]["callsign"], "FIN1")
        self.assertEqual(aircraft[0]["registration"], "OH-ATI")
        self.assertEqual(aircraft[0]["type_code"], "AT75")
        self.assertEqual(aircraft[0]["type_description"], "ATR 72-500")
        self.assertEqual(aircraft[0]["owner_operator"], "Finnair Oyj")
        self.assertFalse(aircraft[0]["is_military"])
        self.assertNotIn("receiver_latitude", aircraft[0])
        self.assertNotIn("receiver_longitude", aircraft[0])

    def test_military_flag_is_derived_without_exposing_other_database_flags(self):
        payload = {
            "now": 1788084000,
            "aircraft": [{
                "hex": "abc123",
                "dbFlags": 13,
                "seen": 0,
            }],
        }

        _, aircraft = build_current_aircraft(
            payload, datetime(2026, 8, 30, 10, tzinfo=timezone.utc)
        )

        self.assertTrue(aircraft[0]["is_military"])
        self.assertNotIn("db_flags", aircraft[0])

    def test_missing_aircraft_database_fields_remain_unknown(self):
        payload = {
            "now": 1788084000,
            "aircraft": [{"hex": "abc123", "seen": 0}],
        }

        _, aircraft = build_current_aircraft(
            payload, datetime(2026, 8, 30, 10, tzinfo=timezone.utc)
        )

        self.assertIsNone(aircraft[0]["registration"])
        self.assertIsNone(aircraft[0]["type_code"])
        self.assertIsNone(aircraft[0]["type_description"])
        self.assertIsNone(aircraft[0]["owner_operator"])
        self.assertIsNone(aircraft[0]["is_military"])

    def test_sqlite_reader_supports_unix_and_iso_timestamps(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "observations.sqlite"
            connection = sqlite3.connect(database_path)
            connection.execute(
                """
                CREATE TABLE observations (
                    captured_at, icao TEXT, callsign TEXT,
                    latitude REAL, longitude REAL, altitude_ft REAL
                )
                """
            )
            connection.executemany(
                "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (datetime(2026, 8, 30, 10, tzinfo=timezone.utc).timestamp(), "ABC123", "FIN1", 1.0, 0.0, 12000),
                    ("2026-08-30T10:05:00Z", "DEF456", "FIN2", None, None, None),
                    (datetime(2026, 8, 20, 10, tzinfo=timezone.utc).timestamp(), "OLD123", None, None, None, None),
                ],
            )
            connection.commit()
            connection.close()

            rows = read_observations(
                str(database_path), datetime(2026, 8, 29, 10, tzinfo=timezone.utc)
            )

            self.assertEqual({row["icao"] for row in rows}, {"ABC123", "DEF456"})
            self.assertEqual(rows[0]["altitude_ft"], 12000)


class PrivacyTests(unittest.TestCase):
    def test_aircraft_are_sorted_by_identifier_not_by_distance(self):
        payload = {"now": 1788084000, "aircraft": [
            {"hex": "fff111", "lat": 60.0, "lon": 25.0, "seen": 0},
            {"hex": "aaa222", "lat": 61.0, "lon": 26.0, "seen": 0},
        ]}
        _, aircraft = build_current_aircraft(payload, datetime(2026, 8, 30, 10, tzinfo=timezone.utc))
        self.assertEqual([item["icao"] for item in aircraft], ["AAA222", "FFF111"])
        for item in aircraft:
            self.assertFalse(any("distance" in key for key in item))

    def test_passes_contain_no_distance_fields(self):
        rows = [{"captured_at": "2026-08-30T10:00:00Z", "icao": "abc123", "callsign": "FIN1",
                 "latitude": 60.0, "longitude": 25.0}]
        flight_pass = group_passes(rows)[0]
        self.assertFalse(any("closest" in key or "distance" in key for key in flight_pass))


class HealthTests(unittest.TestCase):
    def test_throttled_parsing_accepts_vcgencmd_and_sysfs_forms(self):
        self.assertEqual(parse_throttled("throttled=0x50005"), 0x50005)
        self.assertEqual(parse_throttled("50000"), 0x50000)
        self.assertEqual(parse_throttled("0"), 0)
        self.assertIsNone(parse_throttled(""))
        self.assertIsNone(parse_throttled("throttled=nope"))

    def test_cpu_temperature_is_read_in_celsius(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "temp"
            path.write_text("48312\n", encoding="utf-8")
            self.assertEqual(cpu_temperature_c(str(path)), 48.3)
            self.assertIsNone(cpu_temperature_c(str(Path(directory) / "missing")))

    def test_memory_is_reported_in_megabytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "meminfo"
            path.write_text("MemTotal:        3884096 kB\nMemFree: 1 kB\nMemAvailable:    2048000 kB\n", encoding="utf-8")
            self.assertEqual(memory_megabytes(str(path)), (3793, 2000))

    def test_newest_observation_handles_unix_timestamps_and_missing_database(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "skyscope.db"
            connection = sqlite3.connect(database_path)
            connection.execute("CREATE TABLE observations (captured_at, icao TEXT)")
            connection.execute("INSERT INTO observations VALUES (?, 'ABC123')", (1788084000,))
            connection.commit()
            connection.close()
            self.assertEqual(newest_observation_at(str(database_path)), "2026-08-30T10:00:00Z")
            self.assertIsNone(newest_observation_at(str(Path(directory) / "missing.db")))

    def test_health_contains_no_location_and_uses_readsb_counter(self):
        with tempfile.TemporaryDirectory() as directory:
            health = collect_health({"messages": 12345, "aircraft": []}, str(Path(directory) / "skyscope.db"))
        self.assertEqual(health["readsb_messages_total"], 12345)
        self.assertIsNone(health["collector_last_observation_at"])
        self.assertFalse(any(word in key for key in health for word in ("lat", "lon", "distance", "host")))


if __name__ == "__main__":
    unittest.main()
