"""Optional test using the actual pinned SDK, without starting a network client."""
import importlib.util
import unittest

from carcomputer.cloud import apply_sample


@unittest.skipUnless(importlib.util.find_spec("arduino_iot_cloud"), "optional Cloud SDK not installed")
class SdkTests(unittest.TestCase):
    def test_registered_values_and_location_use_real_sdk(self):
        from arduino_iot_cloud import ArduinoCloudClient, Location, Task
        client = ArduinoCloudClient(device_id="00000000-0000-0000-0000-000000000000",
                                    username="test", password="test")
        for field in ("rpm", "sampleTime", "validFields"):
            client.register(field, value=None)
        client.register("obdFresh", value=False)
        client.register("gpsFresh", value=False)
        client.register(Location("location", lat=None, lon=None))
        client.register(Task("telemetry_reader", on_run=lambda *_: None, interval=10))
        sample = {"updated_at": 100, "obd_fresh": True, "gps_fresh": True,
                  "field_ages": {"rpm": 0}, "telemetry": {
                      "rpm": 1500, "gps": {"lat": 0, "lng": 12, "fixTs": 100000}}}
        apply_sample(client, sample, ["rpm"], 15, now=110)
        self.assertEqual(client["rpm"], 1500)
        self.assertEqual(client["location"].lat, 0)
        self.assertEqual(client["location"].lon, 12)
        self.assertTrue(client["obdFresh"])
        self.assertTrue(client["gpsFresh"])
        self.assertIn("telemetry_reader", client.tasks)
        for coroutine in client.tasks.values():
            coroutine.close()
