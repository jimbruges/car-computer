"""Opening a port is insufficient: require the real Vehicle Console endpoint."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from console_health import console_ready


class HealthTests(unittest.TestCase):
    def test_refused_and_malformed_or_wrong_service_is_unready(self):
        with patch("console_health.urlopen", side_effect=ConnectionRefusedError):
            self.assertFalse(console_ready())
        for data in [b"error page", b"[]", b'{"schema":1}', b" " * (128 * 1024 + 1),
                     b'{"schema":2,"motion":{},"signals":{},"sources":{}}']:
            response = MagicMock()
            response.status = 200
            response.read.return_value = data
            with patch("console_health.urlopen") as request:
                request.return_value.__enter__.return_value = response
                self.assertFalse(console_ready())

    def test_real_schema_without_sensors_is_ready_and_http_error_is_not(self):
        response = MagicMock()
        response.status = 200
        response.read.return_value = json.dumps({"schema": 1, "motion": {"fresh": False}, "signals": {}, "sources": {}}).encode()
        with patch("console_health.urlopen") as request:
            request.return_value.__enter__.return_value = response
            self.assertTrue(console_ready(timeout=.5))
            request.assert_called_with("http://127.0.0.1:7000/api/state", timeout=.5)
            response.status = 503
            self.assertFalse(console_ready())
