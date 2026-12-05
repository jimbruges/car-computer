"""Projection guidance boundaries, expiry and backend-only recording lifetime."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'apps/vehicle-console/python'))
from carcomputer.projection_navigation import navigation
from vehicle_console.console import Console


def route(**fields):
    return {'sessions': {'active': 'androidauto'},
            'navigation': {'active': True, 'maneuverText': 'Turn left', 'roadName': 'High Street',
                           'maneuverDistanceText': '120 m', 'etaText': '21:58', **fields},
            'config': {'wifiPassword': 'never-forward-this'}, 'devices': [{'secret': 'private'}]}


class NavigationTests(unittest.TestCase):
    def test_only_guidance_is_exposed_for_supported_active_session(self):
        state = route()
        result = navigation(state)
        self.assertEqual(result, {'active': True, 'status': 'active', 'source': 'androidauto',
                                 'instruction': 'Turn left', 'road': 'High Street',
                                 'distance': '120 m', 'eta': '21:58'})
        state['sessions']['active'] = 'carplay'
        self.assertEqual(navigation(state)['source'], 'carplay')
        for source in (None, 'airplay', 'unknown'):
            state['sessions']['active'] = source
            self.assertEqual(navigation(state), {'active': False, 'status': 'disconnected', 'source': None})

    def test_ended_or_waiting_route_drops_previous_instruction_image_and_destination(self):
        for active, status in ((False, 'idle'), (None, 'waiting'), (1, 'waiting')):
            result = navigation(route(active=active, destinationName='Home', image='old'))
            self.assertEqual(result, {'active': False, 'status': status, 'source': 'androidauto'})

    def test_image_is_bounded_raster_data_and_text_cannot_expand_host_response(self):
        png = base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'fixture').decode()
        self.assertEqual(navigation(route(image=png))['image'], 'data:image/png;base64,'+png)
        for image in ('https://example.com/private', '<svg/>', '!!!!',
                      base64.b64encode(b'<svg onload="anything"/>').decode(), 'a'*65540):
            self.assertNotIn('image', navigation(route(image=image)))
        result = navigation(route(roadName='Line\nOne\x00', destinationName='x'*100000))
        self.assertEqual(result['road'], 'Line One')
        self.assertEqual(len(result['destination']), 160)
        self.assertLess(len(json.dumps(navigation(route(image=png)))), 128*1024)

    def test_cached_guidance_expires_and_setting_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Console(directory)
            try:
                app.livi = {'available': True, 'dark': True, 'navigation': navigation(route())}
                app.livi_observed = 10
                with patch('vehicle_console.console.time.monotonic', return_value=11):
                    snapshot = app.snapshot()
                    self.assertTrue(snapshot['livi']['navigation']['active'])
                with patch('vehicle_console.console.time.monotonic', return_value=14):
                    self.assertEqual(app.snapshot()['livi']['navigation'], {'active': False, 'status': 'unavailable'})
                # Snapshot cannot mutate the cached host state.
                self.assertTrue(app.livi['navigation']['active'])
                for bad in ({}, {'enabled': 1}, {'enabled': False, 'other': True}):
                    with self.assertRaises(ValueError): app.action('navigation_display', bad)
                app.action('navigation_display', {'enabled': False})
            finally: app.close()
            reopened = Console(directory)
            try: self.assertFalse(reopened.snapshot()['livi']['navigation_enabled'])
            finally: reopened.close()

    def test_host_failure_removes_guidance_immediately(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Console(directory)
            app.livi = {'available': True, 'navigation': navigation(route())}
            def unavailable(*args):
                if args[0] == 'livi_status': app.stop_event.set()
                raise OSError('unavailable')
            app.host.request = unavailable
            try:
                app._host_loop()
                self.assertFalse(app.livi['available'])
                self.assertEqual(app.livi['navigation'], {'active': False, 'status': 'unavailable'})
            finally: app.close()

    def test_vehicle_worker_records_and_advances_trip_without_browser_snapshots(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Console(directory)
            try:
                app.signals.update('speedKph', 0, 'bluetooth-obd', time.monotonic(), 15)
                app.action('vehicle_record_start')
                identifier = app.vehicle_recorder.active
                worker = threading.Thread(target=app._race_loop)
                app.threads.append(worker);worker.start()
                # No /api/state, snapshot or browser client participates.
                time.sleep(.12)
                with app.lock:
                    app.signals.update('speedKph', 10, 'bluetooth-obd', time.monotonic(), 15)
                time.sleep(.12)
                with app.lock:
                    self.assertEqual(app.vehicle_recorder.active, identifier)
                    self.assertGreater(app.vehicle_recorder.count, 0)
                    self.assertEqual(app.trip.snapshot()['vehicle']['speedKph']['max'], 10)
            finally: app.close()


if __name__ == '__main__': unittest.main()
