"""Button preferences are bounded, persistent and preserve other app state."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'apps/vehicle-console/python'))
from vehicle_console.console import Console
from vehicle_console.feedback import DEFAULT_FEEDBACK, saved_feedback


class FeedbackTests(unittest.TestCase):
    def test_preference_survives_restart_preserving_mounting_theme_and_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'settings.json'
            path.write_text(json.dumps({'axes': [2,-1,3], 'theme': 'renaultsport', 'can_enabled': True}))
            console = Console(directory)
            try:
                trip = console.trip.id
                self.assertEqual(console.snapshot()['feedback'], DEFAULT_FEEDBACK)
                console.action('feedback', {'sound': 'lcd', 'volume': 35})
                self.assertEqual(console.trip.id, trip)
                self.assertEqual(console.snapshot()['appearance']['theme'], 'renaultsport')
                self.assertEqual(console.motion.axes, [2,-1,3])
            finally:
                console.close()
            reopened = Console(directory)
            try:
                self.assertEqual(reopened.snapshot()['feedback'], {'sound': 'lcd', 'volume': 35})
                self.assertTrue(reopened.can_enabled)
                self.assertEqual(reopened.motion.axes, [2,-1,3])
                self.assertEqual(reopened.snapshot()['appearance']['theme'], 'renaultsport')
                reopened.action('feedback', {'sound': 'off', 'volume': 0})
                self.assertEqual(reopened.snapshot()['feedback'], {'sound': 'off', 'volume': 0})
            finally:
                reopened.close()

    def test_invalid_feedback_cannot_modify_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            console = Console(directory)
            try:
                console.action('feedback', {'sound': 'chime', 'volume': 100})
                before = console.config_path.read_bytes()
                for payload in [{}, {'sound': 'file.wav', 'volume': 25},
                                {'sound': 'soft', 'volume': True}, {'sound': 'soft', 'volume': 25.5},
                                {'sound': 'soft', 'volume': -1}, {'sound': 'soft', 'volume': 101},
                                {'sound': 'soft', 'volume': 25, 'target': 'shell'}]:
                    with self.assertRaises(ValueError):
                        console.action('feedback', payload)
                    self.assertEqual(console.config_path.read_bytes(), before)
            finally:
                console.close()
        for settings in [{}, {'feedback': None}, {'feedback': {'sound': 'unknown', 'volume': 25}}]:
            self.assertEqual(saved_feedback(settings), DEFAULT_FEEDBACK)


if __name__ == '__main__':
    unittest.main()
