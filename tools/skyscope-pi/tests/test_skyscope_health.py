import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from skyscope_health import check_reception, ping, run  # noqa: E402


NOW = 1_800_000_000


class Fixture:
    def __init__(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.aircraft = root / "aircraft.json"
        self.database = root / "skyscope.db"
        self.state = root / "state.json"
        self.environ = {
            "SKYSCOPE_AIRCRAFT_PATH": str(self.aircraft),
            "SKYSCOPE_DATABASE_PATH": str(self.database),
            "SKYSCOPE_HEALTH_STATE_PATH": str(self.state),
            "SKYSCOPE_HC_HEARTBEAT_URL": "https://hc.example/heartbeat",
            "SKYSCOPE_HC_RECEPTION_URL": "https://hc.example/reception",
        }
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "CREATE TABLE observations (captured_at INTEGER, icao TEXT)"
            )

    def readsb(self, messages, now=NOW):
        self.aircraft.write_text(json.dumps({"now": now, "messages": messages}))

    def observation(self, captured_at):
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "INSERT INTO observations VALUES (?, 'abc123')", (captured_at,)
            )

    def close(self):
        self.directory.cleanup()


class ReceptionTests(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()
        self.addCleanup(self.f.close)

    def check(self, state):
        return check_reception(self.f.environ, NOW, state)

    def test_growing_messages_and_fresh_db_is_ok(self):
        self.f.readsb(1500)
        self.f.observation(NOW - 20)
        ok, reason, state = self.check({"messages": 1000})
        self.assertTrue(ok, reason)
        self.assertEqual(state["messages"], 1500)

    def test_first_run_is_not_ok_but_stores_counter(self):
        self.f.readsb(1500)
        self.f.observation(NOW - 20)
        ok, _, state = self.check({})
        self.assertFalse(ok)
        self.assertEqual(state["messages"], 1500)

    def test_stalled_counter_is_not_ok(self):
        self.f.readsb(1000)
        self.f.observation(NOW - 20)
        ok, reason, _ = self.check({"messages": 1000})
        self.assertFalse(ok)
        self.assertIn("ei kasva", reason)

    def test_readsb_restart_with_new_messages_is_ok(self):
        self.f.readsb(50)
        self.f.observation(NOW - 20)
        ok, reason, _ = self.check({"messages": 900000})
        self.assertTrue(ok, reason)

    def test_old_aircraft_json_is_not_ok(self):
        self.f.readsb(2000, now=NOW - 600)
        self.f.observation(NOW - 20)
        ok, reason, _ = self.check({"messages": 1000})
        self.assertFalse(ok)
        self.assertIn("vanha", reason)

    def test_stale_database_is_not_ok(self):
        self.f.readsb(2000)
        self.f.observation(NOW - 3600)
        ok, reason, _ = self.check({"messages": 1000})
        self.assertFalse(ok)
        self.assertIn("min vanha", reason)

    def test_empty_database_is_not_ok(self):
        self.f.readsb(2000)
        ok, reason, _ = self.check({"messages": 1000})
        self.assertFalse(ok)
        self.assertIn("ei havaintoja", reason)

    def test_missing_aircraft_json_is_not_ok(self):
        self.f.observation(NOW - 20)
        ok, reason, _ = self.check({"messages": 1000})
        self.assertFalse(ok)
        self.assertIn("aircraft.json", reason)

    def test_check_does_not_modify_database(self):
        self.f.readsb(2000)
        self.f.observation(NOW - 20)
        before = self.f.database.read_bytes()
        self.check({"messages": 1000})
        self.assertEqual(self.f.database.read_bytes(), before)


class RunTests(unittest.TestCase):
    def setUp(self):
        self.f = Fixture()
        self.addCleanup(self.f.close)
        self.calls = []

    def pinger(self, url, body=""):
        self.calls.append((url, body))
        return True

    def test_two_runs_ping_heartbeat_then_reception_success(self):
        self.f.observation(NOW - 20)
        self.f.readsb(1000)
        self.assertEqual(run(self.f.environ, NOW, self.pinger), 0)
        self.f.readsb(1200, now=NOW + 300)
        self.assertEqual(run(self.f.environ, NOW + 300, self.pinger), 0)
        urls = [url for url, _ in self.calls]
        self.assertEqual(
            urls,
            [
                "https://hc.example/heartbeat",
                "https://hc.example/reception/log",
                "https://hc.example/heartbeat",
                "https://hc.example/reception",
            ],
        )

    def test_missing_urls_exit_with_error(self):
        del self.f.environ["SKYSCOPE_HC_RECEPTION_URL"]
        self.assertEqual(run(self.f.environ, NOW, self.pinger), 2)
        self.assertEqual(self.calls, [])

    def test_failed_ping_returns_error(self):
        self.f.readsb(1000)
        self.f.observation(NOW - 20)
        self.assertEqual(run(self.f.environ, NOW, lambda url, body="": False), 1)


class PingTests(unittest.TestCase):
    def test_ping_retries_then_gives_up(self):
        attempts = []

        def opener(url, data, timeout):
            attempts.append(url)
            raise OSError("verkko poikki")

        import skyscope_health

        original = skyscope_health.time.sleep
        skyscope_health.time.sleep = lambda seconds: None
        try:
            self.assertFalse(ping("https://hc.example/x", opener=opener))
        finally:
            skyscope_health.time.sleep = original
        self.assertEqual(len(attempts), 3)


if __name__ == "__main__":
    unittest.main()
