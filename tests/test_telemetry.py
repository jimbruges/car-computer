from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest

from carcomputer.bridge import push
from carcomputer.cloud import apply_sample
from carcomputer.elm import decode, supported
from carcomputer.state import State, read_gps


class ElmTests(unittest.TestCase):
    def test_current_data_units(self):
        self.assertEqual(decode("010C\r41 0C 1A F8\r>", 0x0C), ("rpm", 1726))
        self.assertEqual(decode("410D64\r>", 0x0D), ("speedKph", 100))
        self.assertEqual(decode("41057B\r>", 0x05), ("coolantC", 83))
        self.assertEqual(decode("414236B0\r>", 0x42), ("batteryV", 14))
        self.assertEqual(decode("412FFF\r>", 0x2F), ("fuelPct", 100))

    def test_no_data_and_truncated_bytes_are_absent(self):
        for reply in ("NO DATA\r>", "STOPPED\r>", "410C1A\r>", "410CZZFF\r>", "410CFFFF99\r>"):
            self.assertIsNone(decode(reply, 0x0C))

    def test_conflicting_ecus_are_absent(self):
        self.assertIsNone(decode("410D32\r410D40\r>", 0x0D))
        self.assertEqual(decode("410D32\r410D32\r>", 0x0D), ("speedKph", 50))

    def test_echo_searching_and_headers_are_not_readings(self):
        self.assertEqual(decode("010D\rSEARCHING...\r410D32\r>", 0x0D), ("speedKph", 50))
        self.assertIsNone(decode("7E803410D32\r>", 0x0D))

    def test_supported_mask_and_next_page_bit(self):
        self.assertEqual(supported("410000180001\r>", 0), {0x0C, 0x0D, 0x20})
        self.assertEqual(supported("412080000000\r>", 0x20), {0x21})
        with self.assertRaises(ValueError):
            supported("NO DATA\r>", 0)


class StateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = State(self.temp.name, limit=3)

    def tearDown(self):
        self.state.close()
        self.temp.cleanup()

    def test_each_reading_expires_independently(self):
        self.state.update("rpm", 2200, now=10)
        self.state.update("speedKph", 50, now=20)
        snapshot = self.state.snapshot(15, True, now=30)
        self.assertIsNone(snapshot["telemetry"]["rpm"])
        self.assertEqual(snapshot["telemetry"]["speedKph"], 50)
        self.assertTrue(snapshot["obd_fresh"])

    def test_disconnect_and_gps_loss_are_explicit(self):
        self.state.update("rpm", 2200, now=10)
        snapshot = self.state.snapshot(15, False, now=30)
        self.assertFalse(snapshot["obd_fresh"])
        self.assertFalse(snapshot["gps_fresh"])
        self.assertIsNone(snapshot["telemetry"]["rpm"])
        self.assertIsNone(snapshot["telemetry"]["gps"])

    def test_latest_snapshot_and_bounded_history(self):
        for index in range(8):
            snapshot = self.state.snapshot(15, False)
            snapshot["sequence"] = index
            self.state.save(snapshot)
        self.assertEqual(self.state.db.execute("SELECT COUNT(*) FROM samples").fetchone()[0], 3)
        self.assertEqual(json.loads((Path(self.temp.name) / "latest.json").read_text())["sequence"], 7)

    def test_history_prunes_gapped_ids_and_reduced_limits_without_scanning_retained_payloads(self):
        self.state.db.executemany('INSERT INTO samples(id,payload) VALUES (?,?)',
                                 [(10,'{}'),(20,'{}'),(40,'{}'),(90,'{}')])
        self.state.db.commit()
        self.state.save({'sequence':1})
        self.assertEqual([row[0] for row in self.state.db.execute('SELECT id FROM samples ORDER BY id')],[40,90,91])
        self.state.limit=1
        self.state.save({'sequence':2})
        self.assertEqual(self.state.db.execute('SELECT id FROM samples').fetchall(),[(92,)])
        plan=self.state.db.execute('EXPLAIN QUERY PLAN DELETE FROM samples WHERE id <= (SELECT id FROM samples ORDER BY id DESC LIMIT 1 OFFSET ?)',(1,)).fetchall()
        self.assertTrue(any('SEARCH samples USING INTEGER PRIMARY KEY' in row[-1] for row in plan),plan)

    def test_gps_freshness_validation_including_equator(self):
        path = Path(self.temp.name) / "gps.json"
        path.write_text(json.dumps({"lat": 0, "lng": 12, "ts": 100}))
        self.assertEqual(read_gps(str(path), 15, now=110)["lat"], 0)
        self.assertIsNone(read_gps(str(path), 15, now=120))
        self.assertIsNone(read_gps(str(path), 15, now=99))
        for bad in (True, 91, float("nan")):
            path.write_text(json.dumps({"lat": bad, "lng": 12, "ts": 100}))
            self.assertIsNone(read_gps(str(path), 15, now=110))

    def test_malformed_gps_does_not_stop_obd(self):
        path = Path(self.temp.name) / "gps.json"
        path.write_text("{incomplete")
        self.assertIsNone(read_gps(str(path), 15))
        self.assertIsNone(read_gps("/missing/gps.json", 15))


class CloudTests(unittest.TestCase):
    def test_stale_data_changes_flags_without_uploading_old_values(self):
        client = {"rpm": 1000}
        sample = {"updated_at": 100, "obd_fresh": True, "gps_fresh": True,
                  "telemetry": {"rpm": 3000, "gps": {"lat": 50, "lng": 1}}}
        apply_sample(client, sample, ["rpm"], 15, now=120)
        self.assertFalse(client["obdFresh"])
        self.assertFalse(client["gpsFresh"])
        self.assertEqual(client["rpm"], 1000)
        self.assertNotIn("sampleTime", client)
        self.assertEqual(client["validFields"], "")

    def test_null_values_are_not_replaced_with_zero(self):
        client = {"rpm": 1000}
        sample = {"updated_at": 100, "obd_fresh": False, "gps_fresh": False,
                  "field_ages": {"speedKph": 0},
                  "telemetry": {"rpm": None, "speedKph": 0, "gps": None}}
        apply_sample(client, sample, ["rpm", "speedKph"], 15, now=110)
        self.assertEqual(client["rpm"], 1000)
        self.assertEqual(client["speedKph"], 0)
        self.assertTrue(client["sampleTime"].startswith("1970-01-01T00:01:40"))
        self.assertEqual(client["validFields"], "speedKph")

    def test_location_uses_sdk_lon_and_zero_is_valid(self):
        class Location:
            lat = None
            lon = None
        client = {"location": Location()}
        sample = {"updated_at": 100, "obd_fresh": False, "gps_fresh": True,
                  "telemetry": {"gps": {"lat": 0, "lng": 12, "fixTs": 100000}}}
        apply_sample(client, sample, [], 15, now=110)
        self.assertEqual(client["location"].lat, 0)
        self.assertEqual(client["location"].lon, 12)

    def test_upload_delay_does_not_refresh_an_old_reading(self):
        client = {"rpm": 1000}
        sample = {"updated_at": 100, "obd_fresh": True, "gps_fresh": False,
                  "field_ages": {"rpm": 14}, "telemetry": {"rpm": 3000}}
        apply_sample(client, sample, ["rpm"], 15, now=102)
        self.assertFalse(client["obdFresh"])
        self.assertEqual(client["rpm"], 1000)


class HttpTests(unittest.TestCase):
    def test_post_matches_livi_contract(self):
        received = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path, self.headers["Content-Type"],
                                 json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"{}")
            def log_message(self, *_):
                pass
        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            push(f"http://127.0.0.1:{server.server_port}/telemetry", {"rpm": 1500, "gps": None})
            self.assertEqual(received, [("/telemetry", "application/json", {"rpm": 1500, "gps": None})])
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
