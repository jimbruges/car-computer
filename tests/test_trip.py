"""Session statistics use observations rather than page refreshes."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'apps/vehicle-console/python'))
from vehicle_console.console import Console
from vehicle_console.trip import Trip


def signal(at, value, source='bluetooth-obd', fresh=True):
    return {'speedKph': {'observed': at, 'value': value, 'source': source, 'fresh': fresh}}


def motion(clock, value, observed=1, seq=None, clipped=False):
    return {'boot': 1, 'mcu_ms': clock, 'seq': clock if seq is None else seq,
            'observed': observed, 'relative_g': value, 'clipped': clipped}


class TripTests(unittest.TestCase):
    def test_average_is_time_weighted_and_includes_stationary_speed(self):
        trip = Trip(now=0, wall=100)
        for at, speed in [(0, 0), (1, 20), (10, 20)]:
            trip.signals(signal(at, speed), now=at)
        stats = trip.snapshot(10)['vehicle']['speedKph']
        self.assertEqual(stats['average'], 19)
        self.assertEqual(stats['min'], 0)
        self.assertEqual(stats['max'], 20)
        self.assertEqual(stats['sampled_seconds'], 10)

    def test_repeated_snapshots_and_idle_browser_do_not_create_data(self):
        trip = Trip(now=0)
        trip.signals(signal(1, 20), now=1)
        for at in [1.1, 2, 5, 9]:
            trip.signals(signal(1, 20), now=at)
        stats = trip.snapshot(10)['vehicle']['speedKph']
        self.assertEqual(stats['samples'], 1)
        self.assertIsNone(stats['average'])
        self.assertEqual(trip.snapshot(20)['vehicle']['speedKph'], stats)

    def test_missing_stale_long_gap_and_source_switch_do_not_fill_outages(self):
        trip = Trip(now=0)
        trip.signals(signal(0, 0), now=0)
        trip.signals(signal(1, 20), now=1)
        trip.signals({}, now=2)
        trip.signals(signal(10, 100), now=10)
        trip.signals(signal(11, 100, source='mcu-can'), now=11)
        trip.signals(signal(12, 100, source='mcu-can', fresh=False), now=12)
        trip.signals(signal(30, 200, source='mcu-can'), now=30)
        trip.signals(signal(50, 300, source='mcu-can'), now=50)
        stats = trip.snapshot(50)['vehicle']['speedKph']
        self.assertEqual(stats['average'], 10)
        self.assertEqual(stats['sampled_seconds'], 1)
        self.assertEqual(stats['max'], 300)

    def test_reset_drops_history_and_ignores_buffered_pre_reset_readings(self):
        trip = Trip(now=0)
        trip.signals(signal(1, 20), now=1)
        identifier = trip.id
        trip.reset(now=5, wall=105)
        trip.signals(signal(1, 20), now=6)
        self.assertNotEqual(trip.id, identifier)
        self.assertEqual(trip.snapshot(6)['elapsed_s'], 1)
        self.assertEqual(trip.snapshot(6)['vehicle']['speedKph']['samples'], 0)
        trip.signals(signal(6, 0), now=6)
        trip.signals(signal(7, 0), now=7)
        self.assertEqual(trip.snapshot(7)['vehicle']['speedKph']['average'], 0)

    def test_invalid_values_and_gear_are_not_session_metrics(self):
        trip = Trip(now=0)
        for value in [None, float('nan'), float('inf'), True, -1, 351]:
            trip.signals(signal(1, value), now=1)
        self.assertEqual(trip.snapshot(2)['vehicle']['speedKph']['samples'], 0)
        self.assertNotIn('gear', trip.snapshot(2)['vehicle'])

    def test_older_fallback_source_cannot_bridge_a_gap_or_create_a_peak(self):
        trip = Trip(now=0)
        trip.signals(signal(1, 20, source='mcu-can'), now=1)
        trip.signals(signal(.5, 300), now=1.1)
        trip.signals(signal(2, 20, source='mcu-can'), now=2)
        stats = trip.snapshot(2)['vehicle']['speedKph']
        self.assertEqual(stats['max'], 20)
        self.assertIsNone(stats['average'])

    def test_signed_and_absolute_g_means_preserve_peak_directions(self):
        trip = Trip(now=0)
        trip.motion([motion(0, [1, -1, .1], seq=1),
                     motion(100, [-1, 1, -.1], seq=2)], now=1)
        stats = trip.snapshot(1)['g']
        self.assertEqual(stats['forward']['average'], 0)
        self.assertAlmostEqual(stats['forward']['average_abs'], .5)
        self.assertEqual(stats['left']['peak_abs'], 1)
        self.assertEqual(stats['up']['min'], -.1)
        self.assertEqual(stats['up']['max'], .1)

    def test_g_uses_mcu_clock_rollover_not_arrival_rate(self):
        trip = Trip(now=0)
        trip.motion([motion((1 << 32)-50, [0, 0, 0], observed=1, seq=1),
                     motion(50, [1, 0, 0], observed=1.4, seq=2),
                     motion(250, [1, 0, 0], observed=1.4, seq=3)], now=1.4)
        stats = trip.snapshot(1.4)['g']['forward']
        self.assertAlmostEqual(stats['sampled_seconds'], .3)
        self.assertAlmostEqual(stats['average'], 5/6)

    def test_raw_clipped_sequence_gaps_and_duplicates_are_not_integrated(self):
        trip = Trip(now=0)
        trip.motion([motion(0, [1, 0, 0], seq=1),
                     motion(100, [1, 0, 0], seq=3),
                     motion(100, [3, 0, 0], seq=3),
                     motion(200, [4, 0, 0], seq=4, clipped=True),
                     motion(300, None, seq=5),
                     motion(400, [1, 0, 0], seq=6)], now=1)
        stats = trip.snapshot(1)['g']['forward']
        self.assertEqual(stats['samples'], 3)
        self.assertIsNone(stats['average'])
        self.assertEqual(stats['max'], 1)

    def test_new_calibration_resets_only_g_statistics(self):
        trip = Trip(now=0)
        calibration = {'offset_g': [0, 0, 1], 'calibrated_at': 100}
        trip.sync_motion(1, calibration, [1, 2, 3], now=0)
        trip.motion([motion(0, [1, 0, 0], seq=1)], now=1)
        trip.signals(signal(1, 20), now=1)
        calibration['calibrated_at'] = 102
        trip.sync_motion(1, calibration, [1, 2, 3], now=2)
        self.assertEqual(trip.snapshot(2)['g']['forward']['samples'], 0)
        self.assertEqual(trip.snapshot(2)['vehicle']['speedKph']['max'], 20)

    def test_reset_action_preserves_calibration_settings_and_active_lap(self):
        with tempfile.TemporaryDirectory() as directory:
            console = Console(directory)
            try:
                calibration = {'offset_g': [0, 0, 1], 'axes':[1,2,3], 'calibrated_at':100,
                               'method':'stationary-offset', 'sample_count':200}
                console.motion.calibration = calibration
                console.snapshot()
                saved_settings = console.config_path.read_text()
                console.action('race_laps_start', {'mode': 'manual'})
                identifier = console.trip.id
                with self.assertRaises(ValueError):
                    console.action('trip_reset', {'erase': True})
                self.assertEqual(console.trip.id, identifier)
                console.action('trip_reset')
                self.assertNotEqual(console.trip.id, identifier)
                self.assertEqual(console.motion.calibration, calibration)
                self.assertTrue(console.snapshot()['race']['laps']['active'])
                self.assertEqual(console.config_path.read_text(), saved_settings)
            finally:
                console.close()


if __name__ == '__main__':
    unittest.main()
